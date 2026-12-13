#!/usr/bin/env node
import { readFileSync, statSync } from 'node:fs'
import { isAbsolute,join } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { parseArgs } from 'node:util'
import { CharacterStore } from '../lib/character-store.mjs'
import { parseLessons,importLessons } from '../lib/production-lessons.mjs'

const {values:{file,home,apply}}=parseArgs({options:{file:{type:'string'},home:{type:'string'},apply:{type:'boolean'}}})
if (!file || !home || !isAbsolute(home) || !isAbsolute(file))throw Error('Use --file <absolute jsonl> --home <absolute DSH directory> [--apply]')
if(!statSync(file).isFile() || statSync(file).size>32*1024*1024)throw Error('Use a local journal of at most 32 MiB')
const input=readFileSync(file,'utf8')
if (!apply) {
  const rows=parseLessons(input)
  console.log(JSON.stringify({syntaxOnly:true,imported:false,rows:rows.length,projects:[...new Set(rows.map(x=>x.project))]}))
} else {
  // First-time WAL setup can report SQLITE_BUSY before SQLite starts waiting.
  let store
  for(let attempt=0;!store;attempt++){
    try { store=new CharacterStore(join(home,'feiyu-runtime')) }
    catch(e) {
      if(e.errcode!==5 || attempt>=5)throw e
      await sleep(25*2**attempt)
    }
  }
  try { console.log(JSON.stringify(importLessons(store,input))) }
  finally { store.close() }
}
