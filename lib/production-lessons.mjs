// Explicit local import only. Nothing here schedules, publishes, or changes the persona.
import { createHash } from 'node:crypto'

const code = /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/
const sha = /^[0-9a-f]{64}$/
const kinds = new Set(['user_feedback', 'character_preference', 'observation'])
const states = new Set(['accepted', 'rejected', 'trial'])
const fields = new Set(['origin','state','scope','text','evidence','project','scene','previous','id','at'])
const key = id => 'production:' + id

// backend/studio.py uses json.dumps(sort_keys=True, ensure_ascii=False), on a flat string record.
function digest(row) {
  const keys = Object.keys(row).filter(k => k!=='id' && k!=='at').sort()
  const raw = '{' + keys.map(k => JSON.stringify(k)+': '+JSON.stringify(row[k])).join(', ') + '}'
  return createHash('sha256').update(raw,'utf8').digest('hex')
}

export function parseLessons(text) {
  const rows=text.split(/\r?\n/).filter(s=>s.trim()).map((s,i)=>{
    const r=JSON.parse(s)
    if (!r || Array.isArray(r) || typeof r!=='object' ||
        Object.keys(r).some(k=>!fields.has(k) || typeof r[k]!=='string' || !r[k].trim()) ||
        !kinds.has(r.origin) || !states.has(r.state) || !r.project || !code.test(r.project) ||
        ('scene' in r && !code.test(r.scene)) || ('previous' in r && !sha.test(r.previous)) ||
        !r.scope || Array.from(r.scope).length>160 ||
        ['text','evidence'].some(k=>!r[k] || Array.from(r[k]).length>1200) ||
        !r.at || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)$/.test(r.at) ||
        !Number.isFinite(Date.parse(r.at)) || !sha.test(r.id) || digest(r)!==r.id) {
      throw Error('Invalid production lesson at line '+(i+1))
    }
    return r
  })
  if(!rows.length)throw Error('Empty journal')
  return rows
}

export function importLessons(store, input) {
  const rows=parseLessons(input)
  const {db}=store
  let added=0, reused=0
  db.exec('BEGIN IMMEDIATE')
  try {
    const get=db.prepare('SELECT record FROM production_journal WHERE id=?')
    const insert=db.prepare('INSERT INTO production_journal(id,previous,record) VALUES(?,?,?)')
    for (const r of rows) {
      const id=key(r.id), prev=r.previous?key(r.previous):null
      const existing=get.get(id)
      if (existing) {
        if (JSON.parse(existing.record).at!==r.at)throw Error('Conflicting revision time')
        reused++
        continue
      }
      if (prev) {
        const old=get.get(prev)
        if (!old) throw Error('Missing predecessor')
        const prior=JSON.parse(old.record)
        if (['project','scene','scope','origin'].some(k=>prior[k]!==r[k]))throw Error('Unrelated predecessor')
      }
      const record=JSON.stringify(r)
      insert.run(id,prev,record)
      // Rejected and pending notes stay in the journal, not the model's default context.
      if(r.state==='accepted')store.append({id,kind:'production-lesson',
        source:'studio:'+r.project+(r.scene?'/'+r.scene:'')+'#'+r.id, occurred:r.at,
        coverage:r.origin==='character_preference'?'model-authored':'complete-record',body:record})
      added++
    }
    const active=db.prepare("SELECT count(*) n FROM production_journal j WHERE json_extract(j.record,'$.state')='accepted' AND NOT EXISTS (SELECT 1 FROM production_journal t WHERE t.previous=j.id)").get().n
    db.exec('COMMIT')
    return {added,reused,active,published:false}
  } catch (e) {
    db.exec('ROLLBACK')
    throw e
  }
}
