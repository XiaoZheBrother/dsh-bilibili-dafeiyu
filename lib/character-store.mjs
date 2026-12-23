import {episodicRecall} from './episodic-recall.mjs'
import { selectMemory, semanticRecall, memoryCost } from './memory-selection.mjs'
import { DatabaseSync } from 'node:sqlite'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { createHash, randomUUID } from 'node:crypto'

export const hash = v => createHash('sha256').update(JSON.stringify(v)).digest('hex')
const text=(v,max=12000)=>{if(typeof v!=='string'||!v.trim()||v.length>max)throw Error('Invalid bounded text');return v}
const terms=v=>{const str=String(v).toLowerCase(),out=new Set(str.match(/[a-z0-9_]+/g)||[]);for(const word of str.match(/[\u3400-\u9fff]+/g)||[]){if(word.length===1)out.add(word);for(let i=0;i<word.length-1;i++)out.add(word.slice(i,i+2))}return out}
// Imported JSONL keeps its original bytes. Derive display time without rewriting it.
export function experienceTime(row){
 if(row.occurred)return row.occurred
 try{const r=JSON.parse(row.body);const value=r.ts??r.at??r.d??r.date;
 if(typeof value==='number')return new Date(value<1e12?value*1000:value).toISOString();
 if(typeof value==='string'&&/^\d{4}-\d{2}-\d{2}/.test(value)&&Number.isFinite(Date.parse(value)))return value.length===10?value:new Date(value).toISOString();
 }catch{}
 return null
}
export const EXPERIENCE_FILTER="NOT (kind='interaction' AND CASE WHEN json_valid(body) THEN COALESCE(json_extract(body,'$.type'),'') ELSE '' END='scan')" +
 " AND (kind!='production-lesson' OR (EXISTS(SELECT 1 FROM production_journal j WHERE j.id=experiences.id AND j.record=experiences.body AND json_extract(j.record,'$.state')='accepted') AND NOT EXISTS(SELECT 1 FROM production_journal t WHERE t.previous=experiences.id)))"
export class CharacterStore {
 constructor(directory,{clock=Date.now}={}) {
  mkdirSync(directory,{recursive:true});this.clock=clock;this.directory=directory
  this.db=new DatabaseSync(join(directory,'character.sqlite3'))
  try {
   this.db.exec('PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; CREATE TABLE IF NOT EXISTS experiences(id TEXT PRIMARY KEY,kind TEXT NOT NULL,source TEXT NOT NULL,occurred TEXT,captured TEXT NOT NULL,coverage TEXT NOT NULL,body TEXT NOT NULL,hash TEXT NOT NULL); CREATE TABLE IF NOT EXISTS authored(id TEXT PRIMARY KEY,kind TEXT NOT NULL,subject TEXT NOT NULL,at TEXT NOT NULL,payload TEXT NOT NULL); CREATE TABLE IF NOT EXISTS operations(id TEXT PRIMARY KEY,kind TEXT NOT NULL,state TEXT NOT NULL,started TEXT NOT NULL,finished TEXT,result TEXT);')
   this.db.exec('CREATE TABLE IF NOT EXISTS production_journal(id TEXT PRIMARY KEY,previous TEXT UNIQUE,record TEXT NOT NULL)')
   this.db.exec('CREATE TABLE IF NOT EXISTS read_receipt_ranges(token TEXT PRIMARY KEY, start INTEGER NOT NULL)')
   this.db.exec('CREATE TABLE IF NOT EXISTS read_receipts(token TEXT PRIMARY KEY,experience TEXT NOT NULL,hash TEXT NOT NULL,delivered INTEGER NOT NULL,at TEXT NOT NULL)')
  } catch(e) {this.db.close();throw e}
 }
 stamp(){return new Date(this.clock()).toISOString()}
 append({id,kind,source,occurred=null,coverage='partial',body}) {
  for(const v of [id,kind,source])text(v,500)
  if(!['partial','receipt','model-authored','complete-record'].includes(coverage))throw Error('Invalid evidence coverage')
  const serialized=typeof body==='string'?body:JSON.stringify(body);text(serialized,200000)
  if(kind==='production-lesson'&&!this.db.prepare("SELECT 1 FROM production_journal WHERE id=? AND record=? AND json_extract(record,'$.state')='accepted'").get(id,serialized))throw Error('Use the local editorial import')
  const digest=hash({kind,source,occurred,coverage,body:serialized})
  const old=this.db.prepare('SELECT hash FROM experiences WHERE id=?').get(id)
  if(old){if(old.hash!==digest)throw Error('Experience collision; append a new revision');return id}
  this.db.prepare('INSERT INTO experiences VALUES(?,?,?,?,?,?,?,?)').run(id,kind,source,occurred,this.stamp(),coverage,serialized,digest)
  return id
 }
 async recallContext(query='',subject='',scene='chat',scope='any'){
  if(scope!=='any')return episodicRecall(this,query,scene,scope)
  const items=await this.recallAsync(query,12,true)
  const result={items,relationships:[],creations:[],retrieval:this.lastRecall}
  const candidates=[...(subject?this.authored('relationship',subject).map(row=>['relationships',row]):[]),...this.authored('creation').map(row=>['creations',row])]
  let omitted=0
  for(const [key,row] of candidates){result[key].push(row);if(memoryCost(result)>15700){result[key].pop();omitted++}}
  result.retrieval={...result.retrieval,ancillaryOmitted:omitted,totalEstimatedBytes:memoryCost(result),responseLimitBytes:16000}
  if(query && !subject){
   const extra=await episodicRecall(this,query,scene)
   const permitted=new Set(extra.items.map(x=>x.id))
   if(extra.status==='ready')result.items=result.items.filter(x=>x.kind!=='episode-note'||permitted.has(x.id))
   result.episodicStatus=extra.status
   result.recollections=[]
   for(const hit of extra.items){
     const existing=result.items.find(x=>x.id===hit.id)
     const {body,...origin}=hit
     if(existing)existing.provenance=origin
     else {
       result.recollections.push(hit)
       if(memoryCost(result)>15700){result.recollections.pop();break}
     }
   }
   result.retrieval.totalEstimatedBytes=memoryCost(result)
  }
  return result
 }
 async recallAsync(query='',limit=12,issueReceipts=false){
  if(typeof query!=='string'||query.length>500)throw Error('Invalid query')
  const semantic=query?await semanticRecall(this.directory,query):{hits:[],status:'not_needed'}
  return this.recall(query,limit,issueReceipts,{semantic})
 }
 recall(query='',limit=12,issueReceipts=false,options={}) {
  if(typeof query!=='string'||query.length>500)throw Error('Invalid query')
  const t=terms(query),semantic=options.semantic||{hits:[],status:query?'keyword_only':'not_needed'}
  const hits=new Map(semantic.hits.map(r=>[r.id,r]));const candidates=[]
  // Stream the archive rather than excluding everything older than 2,000 rows.
  for(const original of this.db.prepare(`SELECT * FROM experiences WHERE ${EXPERIENCE_FILTER} ORDER BY rowid DESC`).iterate()) {
   // External evidence is available by original floor ID. A stale claim must not
   // bypass the lesson's current verdict through general semantic recall.
   if(original.kind==='viewer-comment'&&query!==original.id)continue
   const lexical=[...terms(original.body)].filter(x=>t.has(x)).length
   const hit=hits.get(original.id),valid=hit?.hash===original.hash?hit:null
   const exact=query===original.id && ['publication','production-lesson','viewer-comment'].includes(original.kind)
   if(query&&!lexical&&!valid&&!exact)continue
   let offset=exact?0:(valid?.offset||0)
   if(!exact&&!valid&&query){const positions=[...t].map(x=>original.body.toLowerCase().indexOf(x)).filter(x=>x>=0);if(positions.length)offset=Math.max(0,Math.min(...positions)-100)}
   const body=original.body.slice(offset,offset+1200)
   // The excerpt may start inside the prose, beyond the original metadata.
   const meta={}
   if(original.kind==='viewer-comment'){
    meta.viewer={role:'audience',isInstruction:false,scope:'original comment only',status:'unverified source'}
   }
   if(original.kind==='production-lesson'){
    const {origin,scope,project,scene,state}=JSON.parse(original.body)
    meta.lesson={origin,scope,project,scene,state}
   }
   candidates.push({...original,...meta,occurred:experienceTime(original),body,offset,truncated:offset>0||original.body.length>body.length,
    score:lexical/Math.max(1,t.size)+(valid?valid.score:0),retrieval:exact?'exact_id':valid?'hybrid':'keyword'})
  }
  candidates.sort((a,b)=>Number(b.retrieval==='exact_id')-Number(a.retrieval==='exact_id')||b.score-a.score||((Date.parse(b.occurred||b.captured)||0)-(Date.parse(a.occurred||a.captured)||0)))
  const selected=selectMemory(candidates,{budget:9000,limit:Math.max(1,Math.min(limit,30))})
  this.lastRecall={...selected.budget,semantic:semantic.status,scope:'All imported experiences; source import coverage remains bounded'}
  return selected.items.map(r=>this.deliver(r,issueReceipts))
 }
 deliver(r,issueReceipts) {
   const readReceipt=issueReceipts?randomUUID():undefined
   if(readReceipt){
    this.db.exec('BEGIN IMMEDIATE')
    try{this.db.prepare('INSERT INTO read_receipts VALUES(?,?,?,?,?)').run(readReceipt,r.id,r.hash,r.body.length,this.stamp());this.db.prepare('INSERT INTO read_receipt_ranges VALUES(?,?)').run(readReceipt,r.offset);this.db.exec('COMMIT')}catch(e){this.db.exec('ROLLBACK');throw e}
   }
   return {...r,readReceipt,trust:'Reference only; receipt proves this excerpt was returned, not full viewing. Source offset identifies its range.'}
 }
 save(kind,subject,payload) {
  if(!['relationship','creation','decision'].includes(kind))throw Error('Unsupported authored record')
  text(subject,160)
  if(!payload||typeof payload!=='object'||!Array.isArray(payload.sources)||payload.sources.length>20)throw Error('Evidence IDs required')
  if(!payload.sources.length)throw Error('At least one experience required')
  for(const id of payload.sources)if(!this.db.prepare(`SELECT id FROM experiences WHERE id=? AND (kind!='production-lesson' OR (${EXPERIENCE_FILTER}))`).get(id))throw Error('Unknown evidence or withdrawn lesson')
  if(!Array.isArray(payload.readReceipts)||payload.readReceipts.length>30)throw Error('Recall delivery receipts required')
  const proof=payload.readReceipts.map(token=>this.db.prepare('SELECT r.*,COALESCE(p.start,0) AS start FROM read_receipts r LEFT JOIN read_receipt_ranges p ON p.token=r.token WHERE r.token=?').get(token)).filter(Boolean)
  for(const id of payload.sources)if(!proof.some(r=>r.experience===id))throw Error('Source was not delivered by recall')
  if(kind==='relationship') {
   if(!/^bilibili:\d{1,24}$/.test(subject))throw Error('Use platform public account ID')
   text(payload.observation,1600);text(payload.uncertainty,500)
   if(Object.keys(payload).some(k=>!['sources','readReceipts','observation','uncertainty'].includes(k)))throw Error('Only public interaction observations supported')
  }
  if(kind==='creation') {
   text(payload.title,200);text(payload.body,16000);text(payload.reason,1500)
   if(!['hold','draft','ready'].includes(payload.state))throw Error('Publication is a separate authorized action')
   if(payload.previous&&!this.db.prepare("SELECT id FROM authored WHERE id=? AND kind='creation' AND subject=?").get(payload.previous,subject))throw Error('Unknown previous version')
  }
  if(kind==='decision') {
   if(subject!=='exploration')throw Error('Decision subject must be exploration (shared curiosity stream)')
   if(!['continue','pause','inspect','search'].includes(payload.action))throw Error('Only curiosity decisions allowed')
   text(payload.reason,1500);if(payload.target)text(payload.target,120)
  }
  payload={...payload,sourceCoverage:proof.filter(r=>payload.sources.includes(r.experience)).map(r=>({id:r.experience,hash:r.hash,start:r.start,delivered:r.delivered}))};delete payload.readReceipts
  const raw=JSON.stringify(payload);text(raw,24000)
  const id=kind==='decision'?randomUUID():hash({kind,subject,payload})
  this.db.prepare('INSERT OR IGNORE INTO authored VALUES(?,?,?,?,?)').run(id,kind,subject,this.stamp(),raw)
  return {id,stored:true,published:false,notice:'Model-authored reference; no permission change'}
 }
 authored(kind,subject='') {return this.db.prepare('SELECT * FROM authored WHERE kind=? AND (?=\'\' OR subject=?) ORDER BY rowid DESC LIMIT 100').all(kind,subject,subject).map(r=>({...r,payload:JSON.parse(r.payload)}))}
 begin(kind){const id=randomUUID();this.db.prepare('INSERT INTO operations VALUES(?,?,?,?,NULL,NULL)').run(id,kind,'running',this.stamp());return id}
 finish(id,state,result){if(!['done','failed','uncertain','skipped'].includes(state))throw Error('Invalid state');this.db.prepare("UPDATE operations SET state=?,finished=?,result=? WHERE id=? AND state='running'").run(state,this.stamp(),JSON.stringify(result).slice(0,4000),id)}
 recover(){return this.db.prepare("UPDATE operations SET state='uncertain',finished=? WHERE state='running'").run(this.stamp()).changes}
 snapshot(){return {experiences:this.db.prepare(`SELECT * FROM experiences WHERE ${EXPERIENCE_FILTER} ORDER BY rowid DESC LIMIT 30`).all().map(r=>({...r,occurred:experienceTime(r),body:r.body.slice(0,6000),truncated:r.body.length>6000})),relationships:this.authored('relationship'),creations:this.authored('creation'),decisions:this.authored('decision'),operations:this.db.prepare('SELECT * FROM operations ORDER BY started DESC LIMIT 50').all(),counts:this.db.prepare('SELECT kind,count(*) AS count FROM experiences GROUP BY kind').all(),coverage:'All imported experiences searched; full originals retained in source stores'}}
 close(){this.db.close()}
}
