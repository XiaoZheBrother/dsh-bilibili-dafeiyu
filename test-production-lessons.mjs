import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync,rmSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { createHash } from 'node:crypto'
import { CharacterStore } from './lib/character-store.mjs'
import { importLessons } from './lib/production-lessons.mjs'

function entry(fields={}) {
  const r={origin:'user_feedback',scope:'口型校对',project:'dialogue',scene:'intro',text:'先检查说话的嘴',evidence:'样片 00:02',
    state:'accepted',...fields}
  const raw='{'+Object.keys(r).sort().map(k=>JSON.stringify(k)+': '+JSON.stringify(r[k])).join(', ')+'}'
  return {...r,id:createHash('sha256').update(raw).digest('hex'),at:'2026-12-14T03:02:14.000001+00:00'}
}
const lines=(...rows)=>rows.map(x=>JSON.stringify(x)).join('\n')
function archive(t) {
  const dir=mkdtempSync(join(tmpdir(),'production-recall-'))
  const store=new CharacterStore(dir)
  t.after(()=>{store.close();rmSync(dir,{recursive:true,force:true})})
  return store
}

test('approved records have receipts and origins, archival revisions stop being recommended',async t=>{
  const store=archive(t)
  const a=entry(), b=entry({state:'trial',origin:'character_preference'})
  const c=entry({origin:'observation',state:'rejected'})
  const input=lines(a,b,c)
  assert.deepEqual(importLessons(store,input),{added:3,reused:0,active:1,published:false})
  assert.equal(importLessons(store,input).reused,3)
  const hits=(await store.recallContext('口型校对','studio')).items
  assert.equal(hits.length,1)
  assert.equal(JSON.parse(hits[0].body).origin,'user_feedback')
  assert.ok(hits[0].readReceipt)
  const d=entry({previous:a.id,state:'rejected',text:'已停用'})
  const e=entry({previous:b.id,origin:'character_preference',text:'给口型留够位置'})
  const {active}=importLessons(store,lines(d,e))
  assert.equal(active,1)
  assert.equal(store.db.prepare('SELECT count(*) n FROM production_journal').get().n,5)
  assert.equal(store.db.prepare('SELECT count(*) n FROM experiences').get().n,2)
  assert.equal(store.snapshot().experiences.length,1)
  const item=(await store.recallContext('口型校对','studio')).items[0]
  assert.equal(item.id,'production:'+e.id)
  assert.equal(item.coverage,'model-authored')
  assert.throws(()=>store.save('creation','note',{state:'ready',title:'稿件',body:'内容',reason:'校对',
    sources:[hits[0].id],readReceipts:[hits[0].readReceipt]}),/withdrawn/)
  assert.equal(store.db.prepare('SELECT count(*) n FROM authored').get().n,0)
})
test('reject altered evidence, fake origin, missing parents, forks and partial batches',t=>{
  const store=archive(t)
  const a=entry(), b=entry({previous:a.id,text:'修订'})
  assert.throws(()=>importLessons(store,lines({...a,text:'篡改'})))
  assert.throws(()=>importLessons(store,lines(entry({origin:'browser'}))))
  assert.throws(()=>importLessons(store,lines(b)),/Missing/)
  for(const change of [{origin:'observation'},{scope:'另一条'},{project:'another'},{scene:'outro'}])
    assert.throws(()=>importLessons(store,lines(a,entry({previous:a.id,...change}))),/Unrelated/)
  assert.throws(()=>importLessons(store,lines(a,b,entry({previous:a.id,text:'冲突'}))))
  assert.equal(store.db.prepare('SELECT count(*) n FROM production_journal').get().n,0)
  assert.equal(store.snapshot().experiences.length,0)
  assert.throws(()=>store.append({kind:'production-lesson',source:'test',id:'production:x',body:'tampered'}))
})

test('provenance survives a mid-text excerpt, including user feedback',async t=>{
  const store=archive(t)
  const a=entry({text:'说明'.repeat(500)+'右侧弧线',scene:'report'})
  importLessons(store,lines(a))
  const {items:[hit]}=await store.recallContext('右侧弧线','studio')
  assert.ok(hit.offset>500&&!hit.body.includes('user_feedback'))
  assert.deepEqual(hit.lesson,{origin:'user_feedback',scope:a.scope,project:a.project,scene:a.scene,state:'accepted'})
  assert.ok(hit.readReceipt)
})

test('multiple local imports at first open share one journal',async t=>{
  const {execFile}=await import('node:child_process')
  const {promisify}=await import('node:util')
  const {writeFileSync}=await import('node:fs')
  const {fileURLToPath}=await import('node:url')
  const dir=mkdtempSync(join(tmpdir(),'lesson-import-'))
  t.after(()=>rmSync(dir,{recursive:true,force:true}))
  const file=join(dir,'items.jsonl')
  writeFileSync(file,lines(entry()))
  const args=[fileURLToPath(new URL('./bin/import-production-lessons.mjs',import.meta.url)),'--home',dir,'--file',file]
  const preview=JSON.parse((await promisify(execFile)(process.execPath,args)).stdout)
  assert.equal(preview.imported,false)
  const results=await Promise.all(Array.from({length:5},()=>promisify(execFile)(process.execPath,[...args,'--apply'])))
  assert.equal(results.reduce((n,x)=>n+JSON.parse(x.stdout).added,0),1)
  assert.equal(results.reduce((n,x)=>n+JSON.parse(x.stdout).active,0),5)
})
