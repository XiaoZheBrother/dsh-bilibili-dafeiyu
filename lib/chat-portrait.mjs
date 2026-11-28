import { createHash } from 'node:crypto'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

export function installChatPortrait(ctx, register, root) {
  const latest = new WeakMap()
  ctx.on('session/event', (session, event) => {
    if (event.type !== 'user/message') return
    latest.delete(session)
    const {source, content} = event.data
    if (source?.kind !== 'user' || !source.rpcId || !Array.isArray(content)) return
    latest.set(session, {sessionId: session.id, requestId: source.rpcId, seq: event.seq,
      original: content.filter(block => block.type === 'text').map(block => block.text).join('\n')})
  })
  register({name:'feiyu_chat_portrait_note',description:'主对话中，搭档对你的具体反馈请用 partner 保存当轮逐字原话；闲聊、转述或引用他人不记。只有你自己愿意长期保留的偏好才另用 self 写第一人称决定，可以不采纳。不因反馈自动采纳。quote 必须是当前用户消息原文片段。',
    parameters:{kind:{type:'string',required:true},quote:{type:'string',required:true},preference:{type:'string'}},
    execute({kind,quote,preference},exec) {
      const source = latest.get(exec?.agent?.session)
      if (!source || !['partner','self'].includes(kind) || typeof quote !== 'string' || !quote.trim() || quote.length>4000 || !source.original.includes(quote)) return {saved:false,reason:'缺少本轮真实对话原句'}
      const text = kind==='partner'?quote:preference?.trim()
      if (!text || text.length>4000) return {saved:false,reason:'缺少她自己的偏好'}
      const {original,...conversation}=source
      const key=createHash('sha256').update(JSON.stringify([conversation.sessionId,conversation.requestId,kind,text])).digest('hex')
      const folder=join(root,kind)
      mkdirSync(folder,{recursive:true})
      try {writeFileSync(join(folder,'chat-'+key+'.json'),JSON.stringify({author:kind==='self'?'大肥鱼':'搭档',text,conversation:{...conversation,quote}}),{flag:'wx'})}
      catch(error){if(error.code!=='EEXIST')throw error;return {saved:true,alreadyRecorded:true}}
      return {saved:true}
    }})
}
