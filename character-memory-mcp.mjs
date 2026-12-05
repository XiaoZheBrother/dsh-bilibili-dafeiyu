import { createInterface } from 'node:readline'
import { isAbsolute, join } from 'node:path'
import { CharacterStore } from './lib/character-store.mjs'
import { collectExperiences } from './lib/experience-adapter.mjs'
import { installCharacterTools } from './lib/character-tools.mjs'

const home = process.argv[2]
if (!home || !isAbsolute(home)) throw Error('Explicit DSH home required')
const store = new CharacterStore(join(home, 'feiyu-runtime'))
const tools = new Map()
installCharacterTools(tool => tools.set(tool.name, tool), store, () => collectExperiences(store, home))
function descriptor({ name, description, parameters }) {
  const properties = Object.fromEntries(Object.entries(parameters).map(([key, v]) => [key, {type:v.type}]))
  const required = Object.keys(parameters).filter(key => parameters[key].required)
  return {name, description, inputSchema:{type:'object', properties, required, additionalProperties:false}}
}
try {
  for await (const line of createInterface({input:process.stdin})) {
    let req
    try {
      req = JSON.parse(line)
      if (req.id === undefined) continue
      let result
      if (req.method === 'initialize') result = {protocolVersion:'2024-11-05', capabilities:{tools:{}}, serverInfo:{name:'feiyu-memory',version:'1.0'}}
      else if (req.method === 'ping') result = {}
      else if (req.method === 'tools/list') result = {tools:[...tools.values()].map(descriptor)}
      else if (req.method === 'tools/call' && tools.has(req.params?.name)) {
        try {
          const value = await tools.get(req.params.name).execute(req.params.arguments || {})
          result = {content:[{type:'text', text:JSON.stringify(value)}]}
        } catch (error) {result = {isError:true,content:[{type:'text',text:error.message}]}}
      } else throw Error('Unsupported method or tool')
      console.log(JSON.stringify({jsonrpc:'2.0',id:req.id,result}))
    } catch(error) {console.log(JSON.stringify({jsonrpc:'2.0',id:req?.id??null,error:{code:-32602,message:error.message}}))}
  }
} finally {store.close()}
