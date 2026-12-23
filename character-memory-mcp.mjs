import { serve } from './lib/character-transport.mjs'
import { isAbsolute, join } from 'node:path'
import { CharacterStore } from './lib/character-store.mjs'
import { collectExperiences } from './lib/experience-adapter.mjs'
import { installCharacterTools } from './lib/character-tools.mjs'

const home = process.argv[2]
if (!home || !isAbsolute(home)) throw Error('Explicit DSH home required')
const store = new CharacterStore(join(home, 'feiyu-runtime'))
const tools = new Map()
installCharacterTools(tool => tools.set(tool.name, tool), store, () => collectExperiences(store, home))
await serve(store,tools)
