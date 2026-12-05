import assert from 'node:assert/strict'
import {CharacterStore} from './lib/character-store.mjs'
import {mock} from 'node:test'
import {mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {apply} from './index.js'
const home=mkdtempSync(join(tmpdir(),'feiyu-engine-')),tools=[],routes=[],cleanup=[]
const ctx={on(){},get:key=>key==='dshHomePath'?(...p)=>join(home,...p):undefined,logger:{info(){},warn(){}},settings:{},tools:{register:t=>{tools.push(t);return ()=>{}}},webServer:{register:r=>{routes.push(r);return ()=>{}}},effect:fn=>{const c=fn();if(typeof c==='function')cleanup.push(c)}}
const originalClose = CharacterStore.prototype.close
const closed = mock.method(CharacterStore.prototype,'close',function() {
 assert.equal(this.db.isOpen,true)
 originalClose.call(this)
 assert.equal(this.db.isOpen,false)
})
try {
 apply(ctx,{autoRun:false,guardOn:false})
 assert(tools.some(t=>t.name==='feiyu_chat_portrait_note'))
 const recall=tools.find(t=>t.name==='feiyu_experience_recall');assert(recall)
 const result=await recall.execute({query:''});assert.deepEqual(result.items,[])
 assert(routes.some(r=>r.path==='/api/bili-pond'))
} finally {
 for(const close of cleanup.reverse())await close()
 assert.equal(closed.mock.callCount(),1)
 closed.mock.restore()
 rmSync(home,{recursive:true,force:true})
}
