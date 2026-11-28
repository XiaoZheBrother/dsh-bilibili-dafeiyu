import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {join} from 'node:path'
import {execFile} from 'node:child_process'

export async function episodicRecall(store, query, scene='chat', scope='any'){
  let cfg
  try {cfg=JSON.parse(readFileSync(join(store.directory,'episodic-config.json'),'utf8').replace(/^\uFEFF/,''))}
  catch {return {status:'not_configured',items:[]}}
  if(typeof query!=='string'||query.length>500||!query.trim()||typeof scene!=='string'||scene.length>200||!['any','within','across'].includes(scope))return {status:'invalid_query',items:[]}
  if(!cfg || typeof cfg.python!=='string' || !cfg.python.trim() || (cfg.entry && typeof cfg.entry!=='string'))return {status:'not_configured',items:[]}
  return new Promise(resolve=>{
    const child=execFile(cfg.python,[cfg.entry || fileURLToPath(new URL('./episodic.py',import.meta.url)),'query'],{encoding:'utf8',windowsHide:true,timeout:12000,maxBuffer:64000,env:{...process.env,DSH_EPISODIC_ROOT:store.directory,HF_HUB_OFFLINE:'1',PYTHONUTF8:'1'}},(error,out)=>{
      try{resolve(error?{status:'unavailable',items:[]}:{status:'ready',items:(JSON.parse(out) ?? []).filter(x=>x && typeof x.id==='string')})}
      catch{resolve({status:'invalid_response',items:[]})}
    })
    child.stdin.on('error',()=>{})
    child.stdin.end(JSON.stringify({query,scene,scope}))
  })
}
