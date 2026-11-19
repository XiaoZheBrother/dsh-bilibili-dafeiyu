import { DatabaseSync } from 'node:sqlite'
import { dirname, join } from 'node:path'
import { existsSync, readFileSync } from 'node:fs'

export function reservedReplies(file) {
  const ids = new Set()
  if (!existsSync(file)) return ids
  const db = new DatabaseSync(file, { readOnly: true })
  try {
    for (const { target } of db.prepare('SELECT target FROM sends').all()) {
      const match = /^BV[0-9A-Za-z]{10}:([1-9][0-9]*)$/.exec(target)
      if (match) ids.add(match[1])
    }
    return ids
  } finally { db.close() }
}

function processGone(pid) {
  if (!Number.isSafeInteger(pid) || pid <= 0) return false
  try { process.kill(pid, 0); return false }
  catch (e) { return e.code === 'ESRCH' }
}

// Close only the abandoned execution. Never replay its writes or release send reservations.
export function hasUnresolvedRound(db, gone = processGone) {
  const rows = db.prepare("SELECT id,result FROM operations WHERE kind LIKE 'round:%' AND state='uncertain'").all()
  let blocked = false
  for (const row of rows) {
    let run
    try { run = JSON.parse(row.result) } catch {}
    if (!run || !gone(run.hostPid) || !gone(run.pid)) { blocked = true; continue }
    db.prepare("UPDATE operations SET state='failed',result=? WHERE id=? AND state='uncertain'").run(
      JSON.stringify({...run, recovery:'Both recorded processes exited; interrupted round closed without replay; send receipts retained.'}), row.id)
  }
  return blocked
}

export function guardSendReady(file, day, now = Date.now()) {
  if (!existsSync(file)) return true
  const db = new DatabaseSync(file, { readOnly: true })
  try {
    const { count, latest } = db.prepare('SELECT COUNT(CASE WHEN day=? THEN 1 END) AS count, MAX(ts) AS latest FROM sends').get(day)
    const policyFile = join(dirname(file), 'feiyu-policy.json')
    const policy = existsSync(policyFile) ? JSON.parse(readFileSync(policyFile, 'utf8').replace(/^\uFEFF/, '')) : {}
    const limit = Object.hasOwn(policy, 'dailyAttempts') ? policy.dailyAttempts : 20
    return Number.isInteger(limit) && limit >= 1 && limit <= 500 && count < limit && (latest == null || now / 1000 - latest >= 300)
  } finally { db.close() }
}
