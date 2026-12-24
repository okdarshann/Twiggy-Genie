import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, useGet, useAct, J } from './api'
import { GenieOrb } from './GenieOrb'
import './genie.css'

const IDEAS = ['Spicy veg food under ₹300', 'Show me the best pizza', 'Jain food without onion or garlic']
const isPhone = () => matchMedia('(max-width: 760px)').matches

export function Genie() {
  const [query] = useSearchParams()
  const list = useGet('/agent/conversations'), cart = useGet('/cart'), a = useAct()
  const [cid, setCid] = useState<string | null>(null), [msgs, setMsgs] = useState<J[]>([])
  const [pending, setPending] = useState<J>(), [text, setText] = useState(query.get('q') || '')
  const [open, setOpen] = useState(() => !isPhone())
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [msgs, pending, a.busy])

  const send = (path: string, body: J, said: string) => a.run(async () => {
    setMsgs(m => [...m, { role: 'user', message: said }]); setPending(undefined)
    const r = await api(path, 'POST', body)
    setCid(r.conversation_id)
    setPending(r.pending)
    setMsgs(m => [...m, { role: 'assistant', ...r }])
    await list.load()
    await cart.load()
  })

  const closeOnPhone = () => { if (isPhone()) setOpen(false) }
  const newChat = () => { setCid(null); setMsgs([]); setPending(undefined); setText(''); closeOnPhone() }
  const show = (id: string) => {
    setCid(id); setMsgs([]); setPending(undefined); closeOnPhone()
    a.run(async () => { const h = await api('/agent/conversations/' + id); setMsgs(h.messages); setPending(h.pending) })
  }

  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    if (!text.trim() || a.busy) return
    send('/agent/chat', { conversation_id: cid, message: text }, text)
    setText('')
  }
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() }
  }

  const items: J[] = cart.data?.items ?? []
  const empty = msgs.length === 0 && !a.busy && !cid

  return <div className={open ? 'gnx open' : 'gnx'}>
    {!open && <button type="button" className="gnx-icon gnx-opener" aria-label="Open sidebar" onClick={() => setOpen(true)}><PanelIcon /></button>}
    {open && <div className="gnx-shade" onClick={() => setOpen(false)} />}

    {open && <aside className="gnx-side">
      <div className="gnx-brand">
        <button type="button" className="gnx-icon" aria-label="Close sidebar" onClick={() => setOpen(false)}><PanelIcon /></button>
        <span>Twiggy Genie</span>
      </div>
      <button type="button" className="gnx-item" onClick={newChat}><span>＋</span> New chat</button>
      <Link to="/" className="gnx-item"><span>⌂</span> Home</Link>

      <p className="gnx-label">Your basket</p>
      <div className="gnx-basket">
        {items.length === 0 ? <small>Nothing added yet.</small> : <>
          {items.map(i => <div key={i.dish_id}><span>{i.quantity} × {i.name}</span><b>₹{i.line_total}</b></div>)}
          <div><span>Delivery</span><b>₹{cart.data.delivery_fee}</b></div>
          <div className="gnx-total"><span>Total</span><b>₹{cart.data.payable_total}</b></div>
        </>}
      </div>

      <p className="gnx-label">Recent chats</p>
      <div className="gnx-history">
        {list.data?.length ? list.data.map((c: J) =>
          <button type="button" key={c.conversation_id} className={cid === c.conversation_id ? 'gnx-item active' : 'gnx-item'} onClick={() => show(c.conversation_id)}>{c.title}</button>
        ) : <small>Your chats will appear here.</small>}
      </div>
      <div className="gnx-user"><i>G</i> Guest session</div>
    </aside>}

    <main className={empty ? 'gnx-main empty' : 'gnx-main'}>
      {empty ? <h1><GenieOrb /> What shall we eat?</h1> : <div className="gnx-thread"><div className="gnx-col">
        {msgs.map((m, n) => <div key={n} className={'gnx-msg ' + m.role}>
          <p>{m.message}</p>
          {m.data?.map((c: J, k: number) => <div className="gnx-cards" key={k}>
            {c.tool === 'search_restaurants' && c.result.items?.slice(0, 3).map((r: J) =>
              <div key={r.id}><b>{r.name}</b><small>★ {r.rating}, {r.estimated_eta_minutes ?? '—'} min</small></div>)}
            {c.tool === 'get_menu' && c.result.dishes?.slice(0, 3).map((d: J) =>
              <div key={d.id}><b>{d.name}</b><small>₹{d.price}</small></div>)}
          </div>)}
        </div>)}
        {a.busy && <small>Genie is thinking…</small>}
        {pending && !pending.high_value && <div className="gnx-confirm">
          <span>Check your basket, then confirm the order.</span>
          <button type="button" disabled={a.busy} onClick={() => send('/agent/confirm', { conversation_id: cid, preview_id: pending.preview_id }, 'Confirm order')}>Confirm order</button>
        </div>}
        <div ref={end} />
      </div></div>}

      <div className="gnx-dock gnx-col">
        {a.error && <p role="alert" className="gnx-error">{a.error}</p>}
        <form className="gnx-box" onSubmit={submit}>
          <textarea aria-label="Message" rows={1} maxLength={2000} value={text} placeholder="How can I help you today?" onChange={e => setText(e.target.value)} onKeyDown={onKey} />
          <button aria-label="Send message" disabled={a.busy || !text.trim()}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
          </button>
        </form>
        {empty && <div className="gnx-ideas">{IDEAS.map(s => <button type="button" key={s} onClick={() => setText(s)}>{s}</button>)}</div>}
        <small>No allergens are recorded for this guest. Verify ingredients with the restaurant.</small>
      </div>
    </main>
  </div>
}

function PanelIcon() {
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
    <rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" /></svg>
}
