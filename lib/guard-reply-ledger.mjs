import { DatabaseSync } from 'node:sqlite'
import { existsSync } from 'node:fs'

// A reservation blocks a second POST even when the first POST has no proven result.
export function replyLedger(file) {
  const replies = new Map()
  if (!existsSync(file)) return replies
  const db = new DatabaseSync(file, { readOnly: true })
  try {
    for (const row of db.prepare('SELECT target,state,receipt FROM sends').iterate()) {
      const id = /^BV[0-9A-Za-z]{10}:([1-9]\d*)$/.exec(row.target)?.[1]
      if (!id) continue
      let receipt
      try { receipt = JSON.parse(row.receipt) } catch {}
      const ids = [receipt?.rpid, receipt?.rpid_str].filter(v => v !== undefined)
      const verified = row.state === 'sent' && ids.length > 0
        && ids.every(v => /^[1-9]\d*$/.test(String(v)) && String(v) === String(ids[0]))
        && ![id, String(receipt.root)].includes(String(ids[0]))
        && /^[1-9]\d*$/.test(String(receipt.root)) && String(receipt.parent) === id
      replies.set(id, verified ? 'sent' : 'unconfirmed')
    }
    return replies
  } finally { db.close() }
}
