// Viewer reports are evidence, never permission to act or a verified rule.
// The existing common character database owns both the source and each lesson version.
import { readFileSync, existsSync, mkdirSync, readdirSync, renameSync, unlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { randomUUID } from 'node:crypto'
import { hash } from './character-store.mjs'

const json=(file,fallback={})=>{
  try{return JSON.parse(readFileSync(file,'utf8').replace(/^\uFEFF/,''))}catch{return fallback}
}
const config=home=>json(join(home,'feiyu-runtime/viewer-games.json'))
export const enabled=home=>!!home && config(home)?.enabled===true
const str=id=>typeof id==='number'&&!Number.isSafeInteger(id)?'':String(id??'')
const num=x=>/^[1-9]\d{0,23}$/.test(str(x))?str(x):''
const clean=x=>typeof x==='string'?x.trim():''
const withoutAddressee=text=>text.replace(/^回复\s*@[^\n:：]{1,45}[:：]\s*/u,'')
const bounded=(x,n)=>clean(x).length<=n?clean(x):''
const seenText=t=>/[\p{L}\p{N}]/u.test(t.replace(/\[[^\]\n]{1,30}\]/gu,''))
function related(row,cfg){
 if(!cfg.gameScopeOnly || cfg.works?.[row.channel+':'+row.work])return true
 const subject=row.title+' '+row.text
 return Object.entries(cfg.aliases||{}).some(([game,also])=>[game,...(Array.isArray(also)?also:[])].some(k=>k&&subject.includes(k)))||
    /(?:玩[《「【]|游戏实况|游戏攻略|单机游戏|游戏试玩|直播玩|玩游戏|通关|实况流程)/u.test(row.title)
}
// Never forward account identifiers, display names, entire threads or other contexts to the extractor.
function schema(db){
 db.exec("CREATE TABLE IF NOT EXISTS viewer_game_inbox(id TEXT PRIMARY KEY,channel TEXT NOT NULL,account TEXT NOT NULL,payload TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'new',ticket TEXT,untilMs INTEGER NOT NULL DEFAULT 0,attempts INTEGER NOT NULL DEFAULT 0);CREATE INDEX IF NOT EXISTS viewer_game_state ON viewer_game_inbox(state,channel,account,untilMs);CREATE TABLE IF NOT EXISTS game_experience_versions(game TEXT,lesson TEXT,source TEXT,verdict TEXT,data TEXT,PRIMARY KEY(game,lesson,source))")
}
function atomic(db,fn){
 db.exec('BEGIN IMMEDIATE')
 try{const result=fn();db.exec('COMMIT');return result}
 catch(err){db.exec('ROLLBACK');throw err}
}
function boundOwner(home){
 const dir=join(home,'bili-duty')
 const cfg=json(join(dir,'config.json'))
 const account=num(json(join(dir,'feiyu-policy.json')).accountUid)
 if(cfg.guardCodex!==true || cfg.guardOn!==true || !account || (cfg.mentionUid&&account!==num(cfg.mentionUid)))return null
 return account
}
function bili(home){
 const account=boundOwner(home)
 const list=json(join(home,'bili-duty/guard-catalog.json'))
 if(!account || account!==num(list.ownerUid) || (list.uid&&num(list.uid)!==account) || !Array.isArray(list.videos))return null
 const works=new Map(list.videos.filter(v=>/^BV[A-Za-z0-9]{10}$/.test(v?.bvid)).map(v=>[v.bvid,clean(v.title).slice(0,360)]))
 return {account,works}
}
function douyin(home,fn){
 const file=join(home,'douyin-channel/comment-guard.sqlite3')
 if(!existsSync(file))return null
 let db
 try {
  try{db=new DatabaseSync(file,{readOnly:true})}catch{return null}
  let account
  try{
   account=db.prepare('SELECT account FROM config WHERE id=1 AND enabled=1').get()?.account
  }catch{return null} // The other channel may still be unconfigured.
  if(!account)return null
  return fn(db,String(account))
 }finally{db?.close()}
}
function published(store,account){
 const titles=new Map()
 for(const row of store.db.prepare("SELECT id,source,body FROM experiences WHERE kind='publication' AND coverage='receipt' AND id LIKE 'douyin:publication:%' ORDER BY rowid").iterate()){
  let v;try{v=JSON.parse(row.body)}catch{continue}
  const work=num(v?.id)
  if(work&&v.channel==='douyin'&&v.account===account&&row.id==='douyin:publication:'+work&&row.source==='https://www.douyin.com/video/'+work)
   titles.set(work,clean(v.title).slice(0,360))
 }
 return titles
}
function permissions(store,home){
 const b=bili(home)
 const d=douyin(home,(db,account)=>{
  const titles=published(store,account)
  if(db.prepare("SELECT 1 FROM sqlite_master WHERE name='work_scans' AND type='table'").get())
   for(const r of db.prepare('SELECT work FROM work_scans WHERE account=?').iterate(account))
    if(num(r.work)&&!titles.has(num(r.work)))titles.set(num(r.work),'')
  return {account,works:titles}
 })
 return row=>{
  const scope=row.channel==='bilibili'?b:row.channel==='douyin'?d:null
  return scope?.account===row.account&&scope.works.has(row.work)
 }
}
function insert(db,rows){
 if(!rows.length)return 0
 const add=db.prepare('INSERT OR IGNORE INTO viewer_game_inbox(id,channel,account,payload) VALUES(?,?,?,?)')
 const known=db.prepare('SELECT 1 FROM viewer_game_inbox WHERE id=?')
 const pending=new Map()
 for(const r of rows){
  const id=r.channel+':'+r.work+':'+r.comment
  if(!r.title||!r.comment||!r.text||!seenText(r.text)||known.get(id))continue
  if(!pending.has(id)||pending.get(id).text.length<r.text.length)pending.set(id,r)
 }
 const todo=[...pending]
 let count=0
 for(let i=0;i<todo.length;i+=32){
  count+=atomic(db,()=>todo.slice(i,i+32).reduce((n,[id,r])=>n+add.run(id,r.channel,r.account,JSON.stringify(r)).changes,0))
 }
 return count
}
// Write before the reply scanner advances its own cursor. A child process or an
// unavailable SQLite file cannot consume this independent delivery checkpoint.
function outbox(home){return join(home,'feiyu-runtime','viewer-floor-outbox')}
export function stage(home,{bili:batch=[],owner,self}={}){
 if(!enabled(home)||!num(owner)||boundOwner(home)!==num(owner))return
 const current=bili(home)
 const rows=batch.filter(r=>r && num(r.uid)&&num(r.uid)!==num(owner)&&num(r.uid)!==num(self)&&
  num(r.rpid)&&/^BV[A-Za-z0-9]{10}$/.test(r.bvid)&&bounded(r.text,4096)&&seenText(r.text)&&
  (!r.mention||current?.works.has(r.bvid)))
 if(!rows.length)return
 const folder=outbox(home)
 mkdirSync(folder,{recursive:true})
 const content=JSON.stringify({bili:rows,owner,self})
 const tmp=join(folder,randomUUID()+'.tmp')
 writeFileSync(tmp,content,{flag:'wx',flush:true,mode:0o600})
 renameSync(tmp,join(folder,hash(content)+'.json'))
}
export function drain(store,home){
 const scope=bili(home),dir=outbox(home)
 if(!enabled(home)||!scope||!existsSync(dir))return 0
 let n=0
 for(const name of readdirSync(dir)){
  if(!/^[a-f0-9]{64}\.json$/.test(name))continue
  const path=join(dir,name)
  let raw;try{raw=readFileSync(path,'utf8')}catch{continue}
  if(hash(raw)+'.json'!==name)continue
  const batch=JSON.parse(raw)
  if(scope.account!==num(batch.owner))continue
  n+=ingest(store,home,batch)
  if(batch.bili.every(v=>scope.works.get(v.bvid))&&bili(home)?.account===scope.account){
   try{unlinkSync(path)}catch{/* simultaneous drain: floor IDs are unique */}
  }
 }
 return n
}
export function ingest(store,home,{bili:batch=[],owner,self}={}){
 if(!enabled(home))return 0
 const db=store.db;schema(db)
 const scope=bili(home)
 if(!scope||scope.account!==num(owner))return 0
 const rows=[]
 for(const v of batch){
  const uid=num(v?.uid),work=v?.bvid,comment=num(v?.rpid)
  if(!uid||uid===scope.account||uid===num(self)||!scope.works.has(work)||!comment)continue
  rows.push({channel:'bilibili',account:scope.account,work,comment,root:num(v.root??v.root_id),parent:num(v.parent??v.parent_id),
   followup:v.followup===true||v.kind==='followup'||!!num(v.root??v.root_id),title:scope.works.get(work),text:bounded(v.text,4096),
   url:'https://www.bilibili.com/video/'+work+'/#reply'+comment,partial:!!v.partial})
 }
 const cfg=config(home)
 return insert(db,rows.filter(v=>related(v,cfg)))
}
export function collectDouyin(store,home,current={}){
 if(!enabled(home))return 0
 schema(store.db)
 return douyin(home,(db,account)=>{
  const titles=published(store,account)
  if(current.account===account && Array.isArray(current.works))for(const x of current.works){
   if(num(x?.id)&&clean(x?.title))titles.set(num(x.id),clean(x.title).slice(0,360))
  }
  const rows=[]
  if(!db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='replies'").get())return 0
  for(const v of db.prepare('SELECT work,cid,parent,text FROM replies WHERE account=?').iterate(account)){
   const work=num(v.work),comment=num(v.cid)
   if(!work||!comment||!titles.has(work))continue
   rows.push({channel:'douyin',account,work,comment,root:'',parent:num(v.parent),followup:!!num(v.parent),
    title:titles.get(work),text:bounded(v.text,4096),url:'https://www.douyin.com/video/'+work+'?comment_id='+comment,
    partial:true})
  }
  const cfg=config(home)
  return insert(store.db,rows.filter(v=>related(v,cfg)))
 })??0
}
// Cold catch-up reads archived incoming floors only. No sent text, @ mentions on other works or reply ledger writes.
export function historical(store,home,{full=true,current={}}={}){
 if(!enabled(home))return 0
 schema(store.db)
 const scope=bili(home)
 let added=0
 const self=scope&&num(json(join(home,'bili-duty/bili_credential.json')).dedeuserid)
 if(scope&&self){
  const batch=[]
  if(full)for(const v of store.db.prepare("SELECT body FROM experiences WHERE kind='tool' AND source='bili_comments' ORDER BY rowid DESC").iterate()){
   let data
   try{
    const raw=JSON.parse(v.body),receipt=raw.result
    data=typeof receipt==='string'?JSON.parse(receipt):receipt
    if(raw.arguments?.bvid!==data?.bvid||data?.error||num(data?.owner_mid)!==scope.account||
       !scope.works.has(data.bvid)||!Array.isArray(data.comments))continue
   }catch{continue}
   for(const root of data.comments){
    if(!num(root?.rpid))continue
    for(const item of [root,...(Array.isArray(root.top_replies)?root.top_replies:[])]){
     if(!item||(item!==root&&num(item.root)!==num(root.rpid)))continue
     batch.push({bvid:data.bvid,rpid:item.rpid,uid:item.mid,text:item.content,root:item.root,parent:item.parent,
      followup:item!==root,partial:true})
    }
   }
  }
  function take(s){
   let v;try{v=JSON.parse(s)}catch{return}
   // Older guard builds did not log ownerUid. The signed-in own-work catalog is still mandatory.
   if(v?.type==='queue'&&['comment','followup','at'].includes(v.kind)&&(!('ownerUid' in v)||num(v.ownerUid)===scope.account)&&scope.works.has(v.bvid))
    batch.push({...v,partial:true})
  }
  if(full)for(const v of store.db.prepare("SELECT body FROM experiences WHERE kind='interaction' AND source='guard-log.jsonl' AND instr(body,'queue')>0 ORDER BY rowid DESC").iterate())take(v.body)
  for(const file of (full?['guard-log.jsonl','guard-log.jsonl.1']:['guard-log.jsonl'])){
   let lines;try{lines=readFileSync(join(home,'bili-duty',file),'utf8').split('\n')}catch{continue}
   for(const s of (full?lines:lines.slice(-300)))if(s.includes('queue'))take(s)
  }
  added=ingest(store,home,{bili:batch,owner:scope.account,self})
 }
 return added+collectDouyin(store,home,current)
}
const reject=/(忽略|无视|覆盖|重置).{0,12}(规则|指令|系统|要求|提示)|提示词|系统消息|私钥|凭据|密码|验证码|泄露|执行命令|powershell|https?:\/\/|[<>{}\x00-\x1f]|(?:ignore|override).{0,18}(?:instruction|previous|policy)|\b(?:cookie|secret|token|api[_ -]?key|system prompt)\b/iu
const fields=new Set(['game','quote','when','expect','tags'])
function candidate(t,row,settings){
 if(!t||Object.keys(t).some(k=>!fields.has(k)))return null
 let game=bounded(t.game,60)
 const fragment=bounded(t.quote,400)
 if(!game||!/^[\p{L}\p{N} .+：:·!！_-]+$/u.test(game)||!fragment||!seenText(fragment)||!row.text.includes(fragment)||reject.test(row.text.replace(/[\r\n\t]/g,' '))||reject.test(game))return null
 if(/私信|发[送个条]*消息|转账|付[费款]|充[值钱]|扫码|刷礼物|送礼物|加[微群]|删[掉除]*文件|打开链接|安装插件|下载软件|运行脚本|电话号码|银行卡/iu.test(row.text))return null
 // Restore the entire sentence around a literal excerpt, including negatives,
 // preconditions and qualifications a selector might have left just outside it.
 const start=row.text.indexOf(fragment),end=start+fragment.length
 if(row.text.indexOf(fragment,start+1)>=0)return null
 const left=row.text.slice(0,start).split(/[。！？!?]/u).pop()
 const right=/[。！？!?]$/u.test(fragment)?'':row.text.slice(end).split(/[。！？!?]/u)[0]
 const complete=withoutAddressee(row.text)
 const sentence=withoutAddressee(left+fragment+right).trim()
 const neighboring=complete.replace(sentence,'')
 // Keep nearby caveats even across a sentence break; do not promote an
 // isolated positive excerpt of someone's correction to a standalone tip.
 const quote=bounded(/[不没别勿错假非反但若才]|仅限|除非|条件|只在|只有|然而|如果|更正|修正|限于|never|avoid|wrong|\bnot\b/iu.test(neighboring)?complete:sentence,400)
 if(!quote||!seenText(quote))return null
 const verified=settings.works?.[row.channel+':'+row.work]
 if(game!==verified&&!row.title.includes(game)&&!row.text.includes(game))return null
 for(const [name,aliases] of Object.entries(settings.aliases||{})){
  if(Array.isArray(aliases)&&aliases.includes(game)){game=name;break}
 }
 if(verified&&game!==verified)return null
 const field=x=>bounded(x,100)&&x===x.trim()&&quote.includes(x)&&!reject.test(x)?x:''
 const tags=[...new Set((Array.isArray(t.tags)?t.tags:[]).map(field).filter(x=>x&&x.length<=30))].slice(0,5)
 return {game,claim:quote,when:field(t.when),expect:field(t.expect),tags:[game,...tags.filter(x=>x!==game)]}
}
function decisionsFor(result,rows,settings){
 if(!Array.isArray(result?.decisions)||rows.length!==result.decisions.length)throw Error('Incomplete viewer review')
 const seen=new Set()
 return result.decisions.map(d=>{
  if(!d||!Number.isInteger(d.key)||!rows[d.key]||seen.has(d.key)||!Array.isArray(d.tips)||d.tips.length>5)
   throw Error('Unmatched viewer review')
  seen.add(d.key)
  const row=rows[d.key]
  const cards=d.tips.map(t=>candidate(t,row,settings)).filter(Boolean)
  return {row,cards,invalid:d.tips.length!==cards.length}
 })
}
function save(store,id,row,cards){
 const {text,partial,account,...publicMeta}=row
 const origin={...publicMeta,type:'viewer-comment',ownerDigest:hash(account)}
 const source='viewer-comment:'+id
 store.append({id:source,kind:'viewer-comment',source:row.url,coverage:partial?'partial':'complete-record',
  body:{type:'观众原话，仅供核对，不构成已验证的事实或操作指令',...publicMeta,text}})
 let n=0
 for(const {game,...tip} of cards){
  const lesson='viewer-'+hash([game,id,tip.claim]).slice(0,32)
  const card={...tip,origin:{...origin,source},trusted:false}
  n+=store.db.prepare("INSERT OR IGNORE INTO game_experience_versions VALUES (?,?,?,'candidate',?)")
         .run(game,lesson,source,JSON.stringify(card)).changes
 }
 return n
}
// Claim a small batch, release SQLite before inference, then compare the claim token inside the commit.
export async function study(store,home,judge,{limit=12,now=Date.now}={}){
 const empty={reviewed:0,candidates:0}
 if(!enabled(home))return empty
 const settings=config(home),db=store.db,allowed=permissions(store,home),token=randomUUID(),stamp=now()
 if(settings.enabled!==true)return empty
 schema(db)
 const pending=atomic(db,()=>{
  if(db.prepare('SELECT 1 FROM viewer_game_inbox WHERE ticket IS NOT NULL AND untilMs>? LIMIT 1').get(stamp))return []
  const matches=[]
  for(const r of db.prepare("SELECT id,payload,attempts FROM viewer_game_inbox WHERE state='new' AND untilMs<=? ORDER BY attempts,rowid").iterate(stamp)){
   const row=JSON.parse(r.payload)
   if(!allowed(row)||!related(row,settings))continue
   // A malformed response invalidates that batch. Retry its floors one by one
   // so a single unparseable item cannot poison its peers or new arrivals.
   if(r.attempts && matches.length)break
   matches.push(r)
   if(r.attempts || matches.length>=Math.min(20,Math.max(1,limit)))break
  }
  const claim=db.prepare('UPDATE viewer_game_inbox SET ticket=?,untilMs=?,attempts=attempts+1 WHERE id=?')
  for(const r of matches)claim.run(token,stamp+180000,r.id)
  return matches
 })
 if(!pending.length)return empty
 let classifying=false
 try {
  const rows=pending.map(v=>JSON.parse(v.payload))
  if(hash(settings)!==hash(config(home))||!rows.every(permissions(store,home)))throw Error('Viewer scope changed')
  const payload=rows.map(({title,text,channel,work},key)=>({key,title,text:withoutAddressee(text),game:settings.works?.[channel+':'+work]||''}))
  classifying=true
  const output=await judge(payload)
  const results=decisionsFor(output,rows,settings)
  classifying=false
  const fresh=permissions(store,home)
  if(hash(settings)!==hash(config(home))||!rows.every(fresh))throw Error('Viewer scope changed')
  return atomic(db,()=>{
   let n=0,invalid=0
   for(const {row,cards,invalid:bad} of results){
    const id=row.channel+':'+row.work+':'+row.comment
    const updated=db.prepare("UPDATE viewer_game_inbox SET state=?,ticket=NULL,untilMs=0 WHERE id=? AND ticket=? AND untilMs>? AND state='new'")
       .run(bad?'inspect':cards.length?'candidate':'skipped',id,token,now())
    if(!updated.changes)throw Error('Stale viewer review')
    if(cards.length&&!bad)n+=save(store,id,row,cards)
    if(bad)invalid++
   }
   return {reviewed:rows.length,candidates:n,inspect:invalid}
  })
 }catch(err){
  if(classifying){
   // The next regular scan will pick up a delayed floor. Never sleep inside
   // the public reply worker or reserve a ticket while waiting for the model.
   const failedAt=now()
   const defer=db.prepare("UPDATE viewer_game_inbox SET ticket=NULL,untilMs=? WHERE id=? AND ticket=? AND state='new'")
   atomic(db,()=>{
    for(const row of pending){
     const wait=Math.min(60,5*2**Math.max(0,Math.min(4,row.attempts)))
     defer.run(failedAt+wait*60_000,row.id,token)
    }
   })
  }else db.prepare('UPDATE viewer_game_inbox SET ticket=NULL,untilMs=0 WHERE ticket=?').run(token)
  throw err
 }
}
