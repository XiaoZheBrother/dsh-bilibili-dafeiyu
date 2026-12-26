import { randomUUID } from 'node:crypto'

// A verified Studio request may make bounded callbacks through its Python viewer.
// No browser cookie or general-purpose host credential enters the viewer.
const pending = new Map()
const routes = new Map([
  ['GET /api/settings', ['GET status']],
  ['POST /api/settings', ['GET status', 'POST config', 'GET status']],
  ['POST /api/login/start', ['POST login/start']],
  ['POST /api/login/poll', ['POST login/poll']],
])
export function hostDenial(ctx, req) {
  try {
    if (typeof ctx.connection?.requestRejection !== 'function') return 503
    const code = ctx.connection.requestRejection(req)
    return code === undefined ? undefined : [401,403].includes(code) ? code : 403
  } catch { return 503 }
}
export function delegateViewer(ctx, request, response, path, headers) {
  const calls = routes.get(request.method + ' ' + path.split('?')[0])
  if (!calls) return
  const id = randomUUID()
  const revoke = () => pending.delete(id)
  pending.set(id, {ctx, request, calls: calls.slice(), until: Date.now()+60000})
  response.once('close', revoke)
  response.once('finish', revoke)
  headers['x-feiyu-view'] = id
}
export function pondDenial(ctx, req) {
  const id = req.headers?.['x-feiyu-view']
  if (!id) return hostDenial(ctx, req)
  const item = pending.get(id)
  if (!item || item.ctx !== ctx || item.until <= Date.now() ||
      !['127.0.0.1','::1','::ffff:127.0.0.1'].includes(req.socket?.remoteAddress)) return 403
  const call = item.calls[0]
  if (!call || req.method+' '+req.url !== call.replace(' ', ' /api/bili-pond/')) return 403
  item.calls.shift()
  if (!item.calls.length) pending.delete(id)
  return hostDenial(ctx, item.request)
}
