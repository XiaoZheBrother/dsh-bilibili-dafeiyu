/** A publication task can acknowledge one local receipt. No general recall or edits. */
export function publicationTools(store,subject,source) {
 const m=/^(bilibili-work-(BV[A-Za-z0-9]{10})|douyin-work-([1-9]\d{0,18}))$/.exec(subject)
 const work=m?.[2]||m?.[3]
 const ids=m?.[2] ? ['bilibili:catalog:'+work,'bilibili:publication:'+work+':0',
    'bilibili:public:'+work,'bilibili:creator-status:'+work] : ['douyin:publication:'+work]
 if(!work || !ids.includes(source))throw Error('Invalid publication scope')
 const url=(m[2]?'https://www.bilibili.com/video/':'https://www.douyin.com/video/')+work
 const select=store.db.prepare("SELECT * FROM experiences WHERE id=? AND kind='publication' AND coverage='receipt'")
 function row(){
  const record=select.get(source)
  if(!record || !(record.source===url || (m[2]&&record.source===url+'/')))throw Error('Receipt unavailable')
  return record
 }
 const issued=new Set()
 const receipt=row()
 const string={type:'string',required:true}
 const recall={
  name:'feiyu_experience_recall',description:'仅查本次发布回执，请按给出的完整来源 ID 查询。',
  parameters:{query:string},
  execute({query}){
   if(query!==source || row().hash!==receipt.hash)throw Error('Expected the exact publication source')
   const item=store.deliver({...receipt,offset:0,body:receipt.body.slice(0,1200),
      truncated:receipt.body.length>1200,retrieval:'exact_id'},true)
   issued.add(item.readReceipt)
   return {items:[item]}
  }
 }
 const note={
  name:'feiyu_character_note',description:'只记下刚查到的这一条发布回执。kind 填 creation，subject 填指定作品标识。payload 是 JSON 字符串，含 title、body、reason、state=ready、sources 和 readReceipts 两个单项数组。',
  parameters:{kind:string,subject:string,payload:string},
  execute(args){
   if(args.kind!=='creation'||args.subject!==subject||typeof args.payload!=='string')throw Error('Not this publication')
   const p=JSON.parse(args.payload)
   if(p?.state!=='ready'||Object.keys(p).some(k=>!['title','body','reason','state','sources','readReceipts'].includes(k))
      ||!Array.isArray(p.sources)||p.sources.length!==1||p.sources[0]!==source
      ||!Array.isArray(p.readReceipts)||p.readReceipts.length!==1||!issued.has(p.readReceipts[0]))
     throw Error('Read the scoped receipt first')
   store.db.exec('BEGIN IMMEDIATE')
   try {
    if(row().hash!==receipt.hash)throw Error('Receipt changed')
    // Another local client might have committed while the model was writing.
    const existing=store.db.prepare("SELECT id,payload FROM authored WHERE kind='creation' AND subject=?").all(subject)
    const prior=existing.find(v=>{
     const data=JSON.parse(v.payload)
     if(data.state!=='ready'||!data.sources?.includes(source))return false
     return data.sourceCoverage?.some(c=>c.id===source&&c.hash===receipt.hash&&c.delivered>0&&
       store.db.prepare('SELECT 1 FROM read_receipts r LEFT JOIN read_receipt_ranges z ON z.token=r.token WHERE r.experience=? AND r.hash=? AND r.delivered=? AND COALESCE(z.start,0)=?').get(source,c.hash,c.delivered,c.start??0))
    })
    const result=prior?{id:prior.id,stored:true,alreadyRecorded:true,published:false}:store.save('creation',subject,p)
    store.db.exec('COMMIT')
    return result
   } catch(err){store.db.exec('ROLLBACK');throw err}
  }
 }
 return new Map([[recall.name,recall],[note.name,note]])
}
