import { isAbsolute, join } from 'node:path'
import { CharacterStore } from './character-store.mjs'
import { serve } from './character-transport.mjs'
import { publicationTools } from './publication-tools.mjs'

const [home, subject, source] = process.argv.slice(2)
if (process.argv.length !== 5 || !isAbsolute(home)) throw Error('Explicit publication binding required')
const store = new CharacterStore(join(home,'feiyu-runtime'))
await serve(store,publicationTools(store,subject,source))
