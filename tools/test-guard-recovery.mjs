import assert from 'node:assert/strict'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { guardSendReady, hasUnresolvedRound, reservedReplies } from '../lib/guard-recovery.mjs'

const dir = mkdtempSync(join(tmpdir(), 'guard-ledger-'))
try {
  const file = join(dir, 'sends.sqlite3')
  const ledger = new DatabaseSync(file)
  ledger.exec("CREATE TABLE sends(target TEXT, day TEXT, ts REAL, state TEXT)")
  const insert = ledger.prepare("INSERT INTO sends VALUES (?, '2026-11-20', 1000, ?)")
  for (const [id, state] of [[1,'sent'],[2,'reserved'],[0,'sent']]) insert.run('BV1gusY6kEt5:'+id,state)
  assert.deepEqual([...reservedReplies(file)].sort(), ['1','2'])
  assert.equal(guardSendReady(file,'2026-11-20',1299999),false)
  assert.equal(guardSendReady(file,'2026-11-20',1300000),true)
  for(let i=3;i<20;i++) insert.run('BV1gusY6kEt5:'+i,'sent')
  assert.equal(guardSendReady(file,'2026-11-20',1400000),false)
  writeFileSync(join(dir, 'feiyu-policy.json'), JSON.stringify({ dailyAttempts: 40 }))
  assert.equal(guardSendReady(file,'2026-11-20',1400000),true)
  for(let i=20;i<40;i++) insert.run('BV1gusY6kEt5:'+i,'reserved')
  assert.equal(guardSendReady(file,'2026-11-20',1400000),false)
  ledger.close()
} finally { rmSync(dir,{recursive:true}) }

const db = new DatabaseSync(':memory:')
db.exec("CREATE TABLE operations(id TEXT,kind TEXT,state TEXT,result TEXT)")
const ins=db.prepare("INSERT INTO operations VALUES (?,'round:guard','uncertain',?)")
ins.run('past','{"hostPid":10,"pid":11}')
ins.run('still-alive','{"hostPid":10,"pid":12}')
ins.run('incomplete','{}')
assert.equal(hasUnresolvedRound(db,pid=>[10,11].includes(pid)),true)
assert.deepEqual(db.prepare('SELECT state FROM operations ORDER BY rowid').all().map(r=>r.state),['failed','uncertain','uncertain'])
assert.equal(JSON.parse(db.prepare("SELECT result FROM operations WHERE id='past'").get().result).pid,11)
db.close()
console.log('Guard receipt and recovery cases passed')
