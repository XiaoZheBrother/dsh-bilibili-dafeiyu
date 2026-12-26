import assert from 'node:assert/strict'
import net from 'node:net'
import { mock } from 'node:test'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from './runtime.js'

const home=mkdtempSync(join(tmpdir(),'feiyu-runtime-'))
const routes=[],tools=[],cleanup=[]
const ctx={on(){},
 get:key=>key==='dshHomePath'?(...parts)=>join(home,...parts):undefined,
 logger:{info(){},warn(){}},settings:{register:()=>({})},
 tools:{register:t=>{tools.push(t.name);return ()=>{}}},
 webServer:{register:r=>{routes.push(r);return ()=>{}}},
 effect:fn=>{const close=fn();if(typeof close==='function')cleanup.push(close);return close},
}
// Exercise real socket exclusion on an isolated port, including the second acquisition.
const listen = net.Server.prototype.listen
let testPort = 0
const binding = mock.method(net.Server.prototype, 'listen', function(options, ...rest) {
 if (options?.port === 3091) {
  this.once('listening', () => {testPort = this.address().port})
  return listen.call(this, {...options, port:testPort}, ...rest)
 }
 return listen.call(this, options, ...rest)
})
try {
 await apply(ctx,{autoRun:false,guardOn:false})
 assert(tools.includes('feiyu_chat_portrait_note'))
 assert.equal(new Set(tools).size,tools.length)
 assert(routes.some(r=>r.path==='/api/bili-pond'))
 const pond=routes.find(r=>r.path==='/api/bili-pond')
 async function probe(method,url){
  let status
  await pond.handler({method,url:'/api/bili-pond/'+url,headers:{}},{writeHead:s=>{status=s},end(){},setHeader(){}})
  return status
 }
 assert.equal(await probe('GET','status'),503)
 ctx.connection={requestRejection:()=>401}
 for(const path of ['config','run','install','login/start'])assert.equal(await probe('POST',path),401)
 ctx.connection={requestRejection:()=>undefined}
 assert.equal(await probe('GET','status'),200)
 const identity=routes.find(r=>r.path==='/api/feiyu-runtime/identity')
 let output
 identity.handler({}, {writeHead(){},end:body=>{output=JSON.parse(body)}})
 assert.equal(output.runtime,'dsh-bilibili-dafeiyu')
 while(cleanup.length)await cleanup.pop()()
 // Runtime ownership is process-scoped, even after plugin disposal.
 await assert.rejects(apply(ctx,{}),{code:'EADDRINUSE'})
 console.log('Runtime integration: registered tools, compatibility API, identity, fail-closed hot reload passed; isolated home.')

}catch(e){console.error(e);process.exitCode=1} finally {
 while(cleanup.length)await cleanup.pop()()
 binding.mock.restore()
 await globalThis[Symbol.for('feiyu.runtime.owner')]?.release()
 rmSync(home,{recursive:true,force:true})
}
