import { useCallback, useEffect, useState } from 'react'
export type J = any
export const token = {
  get: () => localStorage.getItem('tg_auth'),
  set: (t: string) => localStorage.setItem('tg_auth', t),
  clear: (redirect = true) => {
    localStorage.removeItem('tg_auth')
    if (redirect && !location.hash.startsWith('#/login')) {
      location.hash = '#/login'
      location.reload()
    }
  },
}
export async function api(path: string, method = 'GET', body?: J): Promise<J> {
  const r = await fetch('/api' + path, { method, body: body && JSON.stringify(body), headers: {
    'Content-Type': 'application/json', ...(token.get() ? { Authorization: 'Bearer ' + token.get() } : {}) } })
  if (r.status === 401 && token.get()) token.clear()
  const d = r.status === 204 ? null : await r.json().catch(() => ({}))
  if (!r.ok) throw Error(typeof d.detail === 'string' ? d.detail : d.detail?.map((e: J) => `${e.loc.at(-1)}: ${e.msg}`).join(', ') || `Request failed (HTTP ${r.status} on ${path})`)
  return d
}
export async function apiStream(path: string, body: J, onEvent: (event: J) => void): Promise<void> {
  const r = await fetch('/api' + path, { method: 'POST', body: JSON.stringify(body), headers: {
    'Content-Type': 'application/json', ...(token.get() ? { Authorization: 'Bearer ' + token.get() } : {}) } })
  if (r.status === 401 && token.get()) token.clear()
  if (!r.ok || !r.body) throw Error('Chat request failed')
  const reader = r.body.getReader(), decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    buffer += decoder.decode(value, { stream: !done })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''
    for (const line of lines) if (line.trim()) {
      const event = JSON.parse(line)
      if (event.type === 'error') throw Error(event.message || 'Chat request failed')
      onEvent(event)
    }
    if (done) break
  }
}
export function useGet(path: string) {
  const [data, setData] = useState<J>(), [error, setError] = useState('')
  const load = useCallback(() => api(path).then(d => { setData(d); setError('') }, e => setError(e.message)), [path])
  useEffect(() => { setData(undefined); load() }, [load])
  return { data, error, load }
}
export function useAct() {
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  const run = async (f: () => Promise<unknown>) => {
    setBusy(true); setError('')
    try { await f(); dispatchEvent(new Event('cart')) } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return { busy, error, run }
}
