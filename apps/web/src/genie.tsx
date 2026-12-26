import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, apiStream, useGet, useAct, J, token } from './api'
import { GenieOrb } from './GenieOrb'
import { photo } from './food'
import { Basket } from './basket'
import { useVoice } from './voice'
import { fixDish, spokenReply } from './speech'
import './genie.css'

const IDEAS = ['Spicy veg food under ₹300', 'Show me biryani places', 'Jain food without onion or garlic']
const isPhone = () => matchMedia('(max-width: 760px)').matches
const YES_SOUNDS = /^(yeah|yep|yup|haan|haan ji|ha ji|yes yes|place it|हां|हाँ|हां जी|हाँ जी)$/i
const NO_SOUNDS = /^(nahi|nahin|mat karo|नहीं|नही|मत करो)$/i

// Formats bold text and bullets, and highlights prices and delivery times.
const HIGHLIGHT = /(\*\*.+?\*\*|₹\s?\d[\d,]*(?:\.\d+)?|≈?\d+\s?min(?:utes|s)?\b)/g
const rich = (text: string) => text.replace(/^\s*[*-]\s+/gm, '• ').split(HIGHLIGHT).map((part, n) => {
  if (n % 2 === 0) return part
  if (part.startsWith('**')) return <b key={n}>{part.slice(2, -2)}</b>
  return <mark key={n} className={part.startsWith('₹') ? 'price' : 'time'}>{part}</mark>
})

// The order preview or the placed order, shown as a bill instead of plain text.
function Bill({ order, placed }: { order: J, placed: boolean }) {
  const to = order.delivery_destination
  return <section className="gnx-bill">
    <header>
      <b>{order.restaurant.name}</b>
      <span className={placed ? 'ok' : ''}>{placed ? 'Order placed' : 'Not placed yet'}</span>
    </header>
    <ul>
      {order.items.map((i: J, n: number) =>
        <li key={n}><span>{i.quantity} × {i.name}</span><span>₹{i.line_total}</span></li>)}
      <li className="dim"><span>Delivery fee</span><span>₹{order.delivery_fee}</span></li>
      <li className="total"><span>Total</span><span>₹{order.total}</span></li>
    </ul>
    <footer>
      {!placed && <>
        {order.high_value_approval_required && <p><b>This high-value order needs a separate approval.</b></p>}
        {to?.address_line_1 && <p>Deliver to <b>{to.address_line_1}, {to.city}</b></p>}
        <p>Arrives in about <b>{order.eta_minutes} minutes</b></p>
        {order.remaining_budget != null && <p>Budget left <b>₹{order.remaining_budget}</b></p>}
        <details><summary>Allergen and delivery notes</summary>
          {order.disclosures.map((d: string) => <p key={d}>{d}</p>)}
        </details>
      </>}
      {placed && <Link to="/account?tab=orders">Track this order</Link>}
    </footer>
  </section>
}

const billOf = (calls: J[] = []) => {
  const placed = calls.find(c => c.tool === 'place_order' && c.result.order_id)
  if (placed) return { order: placed.result, placed: true }
  const preview = calls.find(c => c.tool === 'preview_order' && c.result.preview)
  return preview && { order: preview.result.preview, placed: false }
}

// Cards follow the dishes named in the reply; otherwise show the first few.
const picks = (dishes: J[], reply = '') => {
  const named = dishes.filter(d => reply.includes(d.name))
  return (named.length ? named : dishes).slice(0, 6)
}

export function Genie() {
  const [query] = useSearchParams()
  const list = useGet('/agent/conversations'), cart = useGet('/cart'), a = useAct()
  const me = useGet('/auth/me')
  const [cid, setCid] = useState<string | null>(null), [msgs, setMsgs] = useState<J[]>([])
  const [pending, setPending] = useState<J>(), [text, setText] = useState(query.get('q') || '')
  const [open, setOpen] = useState(() => !isPhone())
  const [thinking, setThinking] = useState(false)
  const cidRef = useRef(cid)
  useEffect(() => { cidRef.current = cid }, [cid])
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [msgs, pending, a.busy])
  // Voice ordering. A confirmation still has to be a spoken "yes" or the button.
  const voice = useVoice(
    said => {
      const short = said.replace(/[.!।]/g, '').trim()
      const shown: string[] = msgs.flatMap(m => (m.data ?? [])
        .flatMap((call: J) => call.result?.dishes?.map((dish: J) => dish.name) ?? []))
      const words = pending && YES_SOUNDS.test(short) ? 'yes'
        : pending && NO_SOUNDS.test(short) ? 'no' : fixDish(said, shown)
      setText(''); say(words)
    },
    setText,
  )
  const [hint, setHint] = useState(() => !localStorage.getItem('tg_voice_seen'))
  const dismissHint = () => { localStorage.setItem('tg_voice_seen', '1'); setHint(false) }
  const startVoice = () => { dismissHint(); voice.toggle() }
  const stopMic = () => { voice.stop(); voice.clearError() }

  const send = (path: string, body: J, said: string) => a.run(async () => {
    setThinking(true)
    voice.hold()
    try {
      setMsgs(m => [...m, { role: 'user', message: said }]); setPending(undefined)
      if (path === '/agent/chat' || path === '/agent/confirm') {
        setMsgs(m => [...m, { role: 'assistant', message: '', data: [], trace: [] }])
        let completed: J | undefined
        let spokenText = ''
        const streamPath = path === '/agent/chat' ? '/agent/chat/stream' : '/agent/confirm/stream'
        await apiStream(streamPath, body, event => {
          if (event.type === 'tool') setMsgs(m => m.map((item, i) => i === m.length - 1
            ? { ...item, trace: [...(item.trace || []), event] } : item))
          if (event.type === 'text') {
            spokenText += event.text
            setMsgs(m => m.map((item, i) => i === m.length - 1
              ? { ...item, message: item.message + event.text } : item))
          }
          if (event.type === 'replace') {
            spokenText = event.text
            setMsgs(m => m.map((item, i) => i === m.length - 1
              ? { ...item, message: event.text } : item))
          }
          if (event.type === 'done') completed = event
        })
        if (!completed) throw Error('Chat stream ended before completion')
        setCid(completed.conversation_id); cidRef.current = completed.conversation_id; setPending(completed.pending)
        const bill = billOf(completed.data)
        const items = bill?.order.items.map((i: J) => `${i.quantity} ${i.name}`).join(', ')
        const hindi = voice.lang === 'hi-IN'
        const dishes = (completed.data ?? []).flatMap((call: J) => call.result?.dishes ?? [])
        voice.speak(!bill ? spokenReply(spokenText, dishes, voice.lang)
          : bill.placed ? (hindi ? `आपका ऑर्डर हो गया। कुल ${bill.order.total} रुपये।`
            : `Done! Your order is placed. Total ${bill.order.total} rupees.`)
          : hindi ? `${bill.order.high_value_approval_required ? 'यह बड़ा ऑर्डर है, इसलिए मैं दो बार पूछूँगा। ' : ''}${items}। कुल ${bill.order.total} रुपये, लगभग ${bill.order.eta_minutes} मिनट में। ऑर्डर करने के लिए हाँ बोलिए।`
          : `Okay, ${items} from ${bill.order.restaurant.name}. That is ${bill.order.total} rupees, in about ${bill.order.eta_minutes} minutes. ` +
            `${bill.order.high_value_approval_required ? 'It is a big order, so I will ask twice. ' : ''}Shall I place it? Say yes.`)
        setMsgs(m => m.map((item, i) => i === m.length - 1
          ? { ...item, data: completed!.data || [], status: completed!.status } : item))
        await list.load(); await cart.load()
        return
      }
      const r = await api(path, 'POST', body)
      setCid(r.conversation_id); cidRef.current = r.conversation_id
      setPending(r.pending)
      setMsgs(m => [...m, { role: 'assistant', ...r }])
      voice.speak(r.message)
      await list.load()
      await cart.load()
    } catch (error) {
      stopMic()
      throw error
    } finally {
      setThinking(false)
    }
  })

  const say = (said: string) => send('/agent/chat', { conversation_id: cidRef.current, message: said }, said)
  const closeOnPhone = () => { if (isPhone()) setOpen(false) }
  const newChat = () => { stopMic(); setCid(null); cidRef.current = null; setMsgs([]); setPending(undefined); setText(''); closeOnPhone() }
  const show = (id: string) => {
    stopMic()
    setCid(id); cidRef.current = id; setMsgs([]); setPending(undefined); closeOnPhone()
    a.run(async () => { const h = await api('/agent/conversations/' + id); setMsgs(h.messages); setPending(h.pending) })
  }

  const remove = (id: string) => {
    if (!window.confirm('Delete this chat?')) return
    a.run(async () => {
      await api('/agent/conversations/' + id, 'DELETE')
      if (id === cid) newChat()
      await list.load()
    })
  }
  const removeAll = () => {
    if (!window.confirm('Delete all chats? This cannot be undone.')) return
    a.run(async () => {
      await api('/agent/conversations', 'DELETE')
      newChat()
      await list.load()
    })
  }

  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    if (!text.trim() || a.busy) return
    stopMic()
    send('/agent/chat', { conversation_id: cidRef.current, message: text }, text)
    setText('')
  }
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() }
  }

  const empty = msgs.length === 0 && !thinking && !cid
  const last = billOf(msgs[msgs.length - 1]?.data)
  const addMore = () => say(last ? `Show me the menu of ${last.order.restaurant.name} so I can add more items`
    : 'Show me the menu again so I can add more items')

  return <div className={open ? 'gnx open' : 'gnx'}>
    {!open && <button type="button" className="gnx-icon gnx-opener" aria-label="Open sidebar" onClick={() => setOpen(true)}><PanelIcon /></button>}
    <Link to="/" className="gnx-icon gnx-home" aria-label="Home" title="Home">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 11l9-8 9 8" />
        <path d="M5 10v10h5v-6h4v6h5V10" />
      </svg>
    </Link>
    {open && <div className="gnx-shade" onClick={() => setOpen(false)} />}

    {open && <aside className="gnx-side">
      <div className="gnx-brand">
        <button type="button" className="gnx-icon" aria-label="Close sidebar" onClick={() => setOpen(false)}><PanelIcon /></button>
        <span>Twiggy Genie</span>
      </div>
      <button type="button" className="gnx-item" onClick={newChat}><span>＋</span> New chat</button>

      <p className="gnx-label">Recent chats</p>
      <div className="gnx-history">
        {list.data?.length ? list.data.map((c: J) =>
          <div className="gnx-row" key={c.conversation_id}>
            <button type="button" className={cid === c.conversation_id ? 'gnx-item active' : 'gnx-item'} onClick={() => show(c.conversation_id)}>{c.title}</button>
            <button type="button" className="gnx-del" disabled={a.busy} onClick={() => remove(c.conversation_id)} aria-label={`Delete chat: ${c.title}`} title="Delete chat"><TrashIcon /></button>
          </div>
        ) : <small>Your chats will appear here.</small>}
      </div>
      <Link to="/account?tab=orders" className="gnx-item gnx-link">Order history</Link>
      {list.data?.length > 0 && <button type="button" className="gnx-item gnx-clear" disabled={a.busy} onClick={removeAll}><TrashIcon /> Delete all chats</button>}
      <div className="gnx-user">
        <i>{me.data?.display_name?.[0] ?? 'G'}</i>
        <span className="gnx-account-name">{me.data?.display_name ?? 'Account'}</span>
        <button type="button" className="gnx-item gnx-signout" onClick={() => { stopMic(); token.clear() }}>Sign out</button>
        {me.error && <small className="gnx-account-error" role="alert">{me.error}</small>}
      </div>
    </aside>}

    <main className={empty ? 'gnx-main empty' : 'gnx-main'}>
      {empty ? <h1><GenieOrb /> What shall we eat?</h1> : <div className="gnx-thread"><div className="gnx-col">
        {msgs.map((m, n) => <div key={n} className={'gnx-msg ' + m.role}>
          {m.trace?.length > 0 && <ul className="gnx-trace" aria-label="Tools used">
            {m.trace.filter((t: J) => t.status !== 'running').map((t: J, k: number) =>
              <li key={k}>{t.status === 'failed' ? '✗' : '✓'} {t.name.replaceAll('_', ' ')}</li>)}
          </ul>}
          {billOf(m.data) ? <Bill {...billOf(m.data)!} />
            : <p>{m.role === 'user' ? m.message : rich(m.message)}</p>}
          {m.data?.map((c: J, k: number) => <div className="gnx-cards" key={k}>
            {c.tool === 'search_restaurants' && c.result.items?.slice(0, 3).map((r: J) =>
              <button type="button" key={r.id} disabled={a.busy} onClick={() => say(`Show me the menu of ${r.name}`)}>
                <i className="gnx-pic" style={photo(r.name)} aria-hidden="true" />
                <b>{r.name}</b><small>★ {r.rating}, {r.estimated_eta_minutes ?? '—'} min</small>
              </button>)}
            {c.tool === 'get_menu' && picks(c.result.dishes ?? [], m.message).map((d: J) =>
              <button type="button" key={d.id} disabled={a.busy}
                onClick={() => say(`Add 1 ${d.name} (₹${d.price}) from ${c.result.restaurant.name} to my cart and show the order preview`)}>
                <i className="gnx-pic" style={photo(d.name)} aria-hidden="true" />
                <b>{d.name}</b><small>₹{d.price} · Order</small>
              </button>)}
          </div>)}
        </div>)}
        {thinking && !(msgs[msgs.length - 1]?.role === 'assistant' && msgs[msgs.length - 1]?.message) && <Thinking />}
        {pending && !a.busy && <div className="gnx-confirm">
          <span>{pending.high_value ? 'High-value order: you will be asked to confirm twice.' : 'Add something else, or pay cash when it arrives.'}</span>
          <div>
            <button type="button" className="alt" onClick={addMore}>Add more items</button>
            {<button type="button" onClick={() => send('/agent/confirm', { conversation_id: cid, preview_id: pending.preview_id }, 'Pay bill on delivery')}>Pay bill on delivery</button>}
          </div>
        </div>}
        {!pending && !a.busy && last?.placed && <div className="gnx-confirm">
          <span>Your order is in. Anything else?</span>
          <div><button type="button" onClick={newChat}>Start a new order</button></div>
        </div>}
        <div ref={end} />
      </div></div>}

      <div className="gnx-dock gnx-col">
        {a.error && <p role="alert" className="gnx-error">{a.error}</p>}
        {voice.error && <p role="alert" className="gnx-error">{voice.error}</p>}
        {voice.supported && hint && voice.state === 'off' && <div className="gnx-hint" role="note">
          <div>
            <b>✨ Try the Genie Speech Assistant</b>
            <span>Just tell Genie what you want. It finds it, reads your total, and orders when you say “yes”.</span>
          </div>
          <button type="button" className="go" onClick={startVoice}>Try voice</button>
          <button type="button" aria-label="Dismiss" onClick={dismissHint}>✕</button>
        </div>}
        {voice.state !== 'off' && <div className={'gnx-voicebar ' + voice.state} role="status">
          <i /><i /><i /><i />
          <span>{voice.state === 'listening' ? (pending ? 'Say “yes” to order, or “no”' : 'Listening…')
            : voice.state === 'thinking' ? 'Genie is working on it…' : 'Genie is speaking. Tap the mic to interrupt'}</span>
          <button type="button" onClick={voice.switchLang} title="Switch voice language">{voice.lang === 'en-IN' ? 'English' : 'हिन्दी'}</button>
          <button type="button" onClick={stopMic}>End</button>
        </div>}
        <form className="gnx-box" onSubmit={submit}>
          <textarea aria-label="Message" rows={1} maxLength={2000} value={text} placeholder={voice.state === 'listening' ? 'Listening…' : 'Tell Genie what you are craving'} onChange={e => { stopMic(); setText(e.target.value) }} onKeyDown={onKey} />
          {voice.supported && <span className="gnx-ring"><i />
            <button type="button" className={'gnx-mic' + (voice.state === 'listening' ? ' on' : hint ? ' glow' : '')}
              onClick={startVoice} aria-label={voice.state === 'off' ? 'Start voice ordering' : voice.state === 'speaking' ? 'Interrupt and speak' : 'Stop voice ordering'} title="Voice ordering">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
              </svg>
            </button>
          </span>}
          <button aria-label="Send message" disabled={a.busy || !text.trim()}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
          </button>
        </form>
        {empty && <div className="gnx-ideas">{IDEAS.map(s => <button type="button" key={s} onClick={() => { stopMic(); setText(s) }}>{s}</button>)}</div>}
        <small>Allergen data is as declared. Please verify ingredients with the restaurant.</small>
      </div>
    </main>
    <Basket cart={cart.data} onChange={() => { setPending(undefined); cart.load() }} />
  </div>
}

function Thinking() {
  return <div className="gnx-think" role="status">
    <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
      <clipPath id="gnx-hex" clipPathUnits="objectBoundingBox">
        <path d="M .42 .045 Q .5 0 .58 .045 L .91 .215 Q .98 .25 .98 .33 L .98 .67 Q .98 .75 .91 .785 L .58 .955 Q .5 1 .42 .955 L .09 .785 Q .02 .75 .02 .67 L .02 .33 Q .02 .25 .09 .215 Z" />
      </clipPath>
    </svg>
    <span className="gnx-orb" aria-hidden="true">
      <span className="gnx-orb-jump"><span className="gnx-orb-body"><i /><i /></span></span>
      <i className="gnx-orb-shadow" />
    </span>
    <span className="gnx-think-label">
      <span>Genie is thinking</span>
      <span className="gnx-dots" aria-hidden="true"><i /><i /><i /></span>
    </span>
  </div>
}

function TrashIcon() {
  return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5" /></svg>
}

function PanelIcon() {
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
    <rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" /></svg>
}
