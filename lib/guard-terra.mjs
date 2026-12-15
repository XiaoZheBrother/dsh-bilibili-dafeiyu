import { Worker, parentPort, workerData } from 'node:worker_threads'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { createRequire } from 'node:module'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

// Use the signed-in CLI as a credential broker. No login file, token in the
// child environment, or additional agent loop is needed.
async function codexCredential() {
  const child = spawn(codexBinary(),
    ['app-server', '--listen', 'stdio://'], { stdio: ['pipe','pipe','ignore'], windowsHide: true })
  const lines = createInterface({ input: child.stdout })
  try {
    return await new Promise((resolve, reject) => {
      const fail = () => reject(new Error('无法取得当前 Codex 登录，请检查 codex login status'))
      const timer = setTimeout(() => { fail(); child.kill() }, 15000)
      child.once('close', () => { clearTimeout(timer); fail() })
      child.once('error', fail)
      child.stdin.on('error', fail)
      const request = (id, method, params) => child.stdin.write(JSON.stringify({ id, method, params }) + '\n')
      lines.on('line', line => {
        let msg
        try { msg = JSON.parse(line) } catch { return fail() }
        if (msg.error) return fail()
        if (msg.id === 1) request(2, 'getAuthStatus', {includeToken:true, refreshToken:false})
        if (msg.id === 2) {
          const r = msg.result
          if (r?.authMethod !== 'chatgpt' || typeof r.authToken !== 'string' || !r.authToken) return fail()
          resolve(r.authToken)
        }
      })
      request(1,'initialize',{clientInfo:{name:'dafeiyu_guard',version:'1'}})
    })
  } finally { lines.close(); child.kill() }
}

export const name = 'dafeiyu-guard-terra'
export const inject = ['llm']
export const route = 'guard-codex-terra'
export const modelId = 'gpt-6.1-terra'

export async function adapterFor(entry,configureProxy=true) {
  const host = createRequire(entry)
  if (configureProxy) await configureNetwork(host)
  const piPath = host.resolve('@deepseek-ai/dsh-llm-pi-ai')
  const { PiAiAdapter } = await import(pathToFileURL(piPath).href)
  const catalogPath = createRequire(piPath).resolve.paths('@earendil-works/pi-ai').map(dir=>join(dir,'@earendil-works/pi-ai/dist/providers/all.js')).find(existsSync)
  const { builtinProviders } = await import(pathToFileURL(catalogPath).href)
  const base = builtinProviders().find(provider => provider.id === 'openai-codex')
  if (base?.baseUrl !== 'https://chatgpt.com/backend-api') throw new Error('Codex transport unavailable')
  const model = { id:modelId, name:'Terra', provider:route, api:'openai-codex-responses',
    baseUrl:base.baseUrl, reasoning:true, input:['text'], contextWindow:128000, maxTokens:8192,
    cost:{input:0,output:0,cacheRead:0,cacheWrite:0} }
  const piProvider = { ...base, id:route, name:'Codex Terra', getModels:()=>[model],
    auth:{apiKey:{name:'Codex login', resolve:async ({credential})=>({auth:{apiKey:credential?.key},source:'Codex login'})}} }
  const profile = { piProvider, displayName:'Codex Terra', modelErrors:new Map(), configuredMaxTokens:new Map(),
    reasoning:'low', streamIdleTimeoutMs:120000, maxRequestImageBytes:20971520,
    requestImagePixelBudget:4194304, requestImageMaxBytes:1048576 }
  const profiles = new Map([[route,profile]])
  return new PiAiAdapter({ profiles:()=>profiles, resolveApiKey:codexCredential })
}
// A resident web host also serves chat and Bilibili. Keep the Codex proxy
// in a worker isolate; both streaming and prepared calls must use that isolate.
async function* isolatedStream(entry,options) {
  const {signal,...request}=options
  signal?.throwIfAborted()
  const w=new Worker(new URL(import.meta.url),{workerData:{biliGrowth:true,entry,request},execArgv:[]})
  const queue=[]
  let wake,finished=false,failure
  const notify=()=>{wake?.();wake=null}
  w.on('message',chunk=>{queue.push(chunk);notify()})
  w.on('error',error=>{failure=error;notify()})
  w.on('exit',code=>{finished=true;if(code&&!failure)failure=Error('Terra worker stopped');notify()})
  const abort=()=>{failure=Error('Terra call cancelled');notify()}
  signal?.addEventListener('abort',abort,{once:true})
  try {
    while(true){
      if(failure)throw failure
      if(queue.length){yield queue.shift();continue}
      if(finished)break
      await new Promise(r=>{wake=r})
    }
  } finally {signal?.removeEventListener('abort',abort);await w.terminate()}
}
let binary
if(workerData?.biliGrowth){
  const adapter=await adapterFor(workerData.entry)
  for await(const chunk of adapter.stream(workerData.request))parentPort.postMessage(chunk)
  parentPort.close()
}
export async function apply(ctx, config={}) {
  const entry=process.argv[1]
  const isolated=config.isolatedCalls===true
  const adapter=await adapterFor(entry,!isolated)
  if(isolated){
    adapter.stream=options=>isolatedStream(entry,options)
    const prepare=adapter.prepareCall.bind(adapter)
    adapter.prepareCall=async(...args)=>({...await prepare(...args),stream:adapter.stream})
  }
  ctx.llm.registerAdapter([route], adapter)
  // During a rolling upgrade, an already loaded parent still archives via guard-log only.
  // A fresh parent stages native floors directly. Never run this inside a model call or a worker.
  if(!parentPort && !process.env.FEIYU_VIEWER_SCAN && process.env.BILI_DUTY_HOME){
    const home=join(process.env.BILI_DUTY_HOME,'..')
    if(existsSync(join(home,'feiyu-runtime','viewer-games.json')))
      import('./viewer-study.mjs').then(({launch})=>launch(home)).catch(()=>{})
  }
}
import { execFileSync } from 'node:child_process'
import { isAbsolute } from 'node:path'
function windowsValue(command) {
  const powershell = join(process.env.SystemRoot, 'System32/WindowsPowerShell/v1.0/powershell.exe')
  return execFileSync(powershell, ['-NoProfile','-NonInteractive','-Command',command],
    {windowsHide:true,encoding:'utf8',timeout:15000}).trim()
}
function codexBinary() {
  if (process.platform !== 'win32') return 'codex'
  if (!binary) {
    const folder = windowsValue('(Get-AppxPackage OpenAI.Codex | Select-Object -First 1).InstallLocation')
    if (!isAbsolute(folder)) throw new Error('未找到已安装的 Codex 桌面版')
    binary = join(folder,'app/resources/codex.exe')
  }
  return binary
}
async function configureNetwork(host) {
  if (process.platform !== 'win32') return
  const proxy = process.env.HTTPS_PROXY || process.env.https_proxy ||
    windowsValue("$v=Get-ItemProperty 'HKCU:/Software/Microsoft/Windows/CurrentVersion/Internet Settings'; if($v.ProxyEnable -eq 1 -and $v.ProxyServer -match '^(127\\.0\\.0\\.1|localhost):[0-9]+$'){ 'http://' + $v.ProxyServer }")
  if (!proxy) return
  const {EnvHttpProxyAgent,setGlobalDispatcher} = host('undici')
  setGlobalDispatcher(new EnvHttpProxyAgent({httpsProxy:proxy,noProxy:[process.env.NO_PROXY,'localhost','127.0.0.1','::1'].filter(Boolean).join(',')}))
}
if (process.argv[2] === '--finalize' && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    const chunks=[]
    for await (const chunk of process.stdin) chunks.push(chunk)
    const {persona,prefix,prompt}=JSON.parse(Buffer.concat(chunks).toString('utf8'))
    const adapter=await adapterFor(process.env.BILI_TERRA_HOST)
    let draft='',finished=false
    for await (const chunk of adapter.stream({provider:route,model:modelId,
      system:persona+'\n角色的表达前缀（不要输出前缀本身）：'+prefix,
      messages:[{role:'user',content:[{type:'text',text:prompt}]}]})) {
      if(chunk.type==='text-delta') draft+=chunk.text
      if(chunk.type==='finish') finished=chunk.reason.kind==='stop'
    }
    if (!finished || !draft.trim()) throw new Error('无完整定稿')
    process.stdout.write(draft)
  } catch { process.exitCode=1 }
}
