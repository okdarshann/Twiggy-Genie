import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, token, useGet, useAct, J } from './api'
import { State } from './shop'
const fields = (e: J) => { e.preventDefault(); return Object.fromEntries(new FormData(e.currentTarget)) as J }

export function Login() {
  const [reg, setReg] = useState(false), [show, setShow] = useState(false), a = useAct()
  return <form className="stack" onSubmit={e => { const v = fields(e); a.run(async () => {
    if (reg) await api('/auth/register', 'POST', v)
    token.set((await api('/auth/login', 'POST', { email: v.email, password: v.password })).access_token)
    location.reload() }) }}>
    <h1>{reg ? 'Create your account' : 'Sign in'}</h1>
    {reg && <input name="display_name" placeholder="Name" required maxLength={100} />}
    <input name="email" type="email" placeholder="Email" required />
    <input name="password" type={show ? 'text' : 'password'} placeholder="Password" required minLength={reg ? 8 : 1} />
    <label><input type="checkbox" onChange={() => setShow(!show)} /> Show password</label>
    <State error={a.error} /><button disabled={a.busy}>{reg ? 'Register' : 'Sign in'}</button>
    <button type="button" className="plain" onClick={() => setReg(!reg)}>{reg ? 'I have an account' : 'Create an account'}</button></form>
}

export function Account() {
  const { data: p, error, load } = useGet('/profile'), a = useAct()
  if (!p) return <State error={error} loading />
  const act = (f: () => Promise<unknown>) => a.run(async () => { await f(); await load() })
  return <><h1>Account</h1><State error={a.error} />
    <form className="stack" onSubmit={e => { const v = fields(e); act(() => api('/profile', 'PATCH', {
      ...(v.diet && { diet: v.diet }), city: v.city || null, default_budget: v.default_budget || null,
      allergens: v.allergens.split(',').map((s: string) => s.trim()).filter(Boolean) })) }}>
      <select name="diet" aria-label="Diet" defaultValue={p.diet ?? ''}><option value="">Diet not set</option><option value="veg">Vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-vegetarian</option></select>
      <input name="city" placeholder="City" defaultValue={p.city ?? ''} />
      <input name="allergens" placeholder="Allergens, separated by commas" defaultValue={p.allergens.join(', ')} />
      <input name="default_budget" type="number" step="0.01" min="1" placeholder="Default budget" defaultValue={p.default_budget ?? ''} />
      <button disabled={a.busy}>Save profile</button></form>
    <h2>Addresses</h2>{p.addresses.map((x: J) => <div className="line" key={x.id}><p>{x.label}: {x.address_line_1}, {x.city} {x.postal_code}{x.is_default && ' (default)'}</p>
      <div className="row">{!x.is_default && <button onClick={() => act(() => api('/addresses/' + x.id, 'PATCH', { is_default: true }))}>Make default</button>}
      <button onClick={() => act(() => api('/addresses/' + x.id, 'DELETE'))}>Delete</button></div></div>)}
    <form className="stack" onSubmit={e => { const v = fields(e); act(() => api('/addresses', 'POST', v)) }}>
      {['label', 'recipient_name', 'phone_number', 'address_line_1', 'city', 'state', 'postal_code'].map(n => <input key={n} name={n} placeholder={n.replace(/_/g, ' ')} required />)}
      <button disabled={a.busy}>Add address</button></form>
    <button onClick={token.clear}>{import.meta.env.DEV ? 'Reset guest session' : 'Sign out'}</button></>
}

export function Checkout() {
  const p = useGet('/profile').data, a = useAct(), nav = useNavigate()
  const [address, setAddress] = useState(''), [pre, setPre] = useState<J>()
  return <><h1>Checkout</h1>
    <select aria-label="Delivery address" value={address} onChange={e => { setAddress(e.target.value); setPre(undefined) }}>
      <option value="">Default address or approximate city location</option>{p?.addresses.map((x: J) => <option key={x.id} value={x.id}>{x.label}: {x.address_line_1}</option>)}</select>
    <p><Link to="/account">Manage addresses</Link></p><State error={a.error} />
    <button disabled={a.busy} onClick={() => { setPre(undefined); a.run(async () => setPre(await api('/orders/preview', 'POST', address ? { address_id: address } : {}))) }}>Preview order</button>
    {pre && <section className="summary"><pre>{pre.summary}</pre>
      {pre.preview.destination_source !== 'saved_address' && <p className="note">Delivery location source: {pre.preview.destination_source}. Check that it is where you want the order.</p>}
      {pre.high_value_approval_required ? <p className="error">Orders above ₹2,000 need trusted approval, which this website cannot give.</p> :
        <button disabled={a.busy} onClick={() => a.run(async () => { const o = await api('/orders/place', 'POST', { confirmation_id: pre.confirmation_id }).catch(e => { setPre(undefined); throw e }); nav('/orders/' + o.order_id, { state: 'placed' }) })}>Confirm and place order</button>}
    </section>}</>
}

export function Orders() {
  const [page, setPage] = useState(1), { data, error } = useGet('/orders?page=' + page)
  return <><h1>Orders</h1><State error={error} loading={!data} />{data?.total === 0 && <p>No orders yet. <Link to="/explore">Find food</Link></p>}
    {data?.items.map((o: J) => <Link className="line" key={o.order_id} to={'/orders/' + o.order_id}><span>{o.restaurant.name}<br />{new Date(o.created_at).toLocaleString()}</span><span>₹{o.total}<br />{o.status.replace(/_/g, ' ')}</span></Link>)}
    {data?.total_pages > 1 && <div className="row"><button disabled={page === 1} onClick={() => setPage(page - 1)}>Newer</button><button disabled={page >= data.total_pages} onClick={() => setPage(page + 1)}>Older</button></div>}</>
}

export function Order() {
  const { id } = useParams(), { data: o, error, load } = useGet('/orders/' + id), a = useAct()
  if (!o) return <State error={error} loading />
  return <><h1>{o.restaurant.name}: {o.status.replace(/_/g, ' ')}</h1><p>Order {o.order_id}</p>
    {o.items.map((i: J) => <p key={i.name}>{i.quantity} × {i.name}, ₹{i.line_total}</p>)}<p><b>Total ₹{o.total}</b></p>
    <ol>{o.history.map((h: J) => <li key={h.to_status}>{h.to_status.replace(/_/g, ' ')}, {new Date(h.occurred_at).toLocaleTimeString()}</li>)}</ol>
    {o.next_status_at && <p>Next update expected {new Date(o.next_status_at).toLocaleTimeString()}</p>}<State error={a.error || error} />
    <div className="row"><button onClick={load}>Refresh status</button>
      {o.can_cancel && <button disabled={a.busy} onClick={() => a.run(async () => { await api(`/orders/${id}/cancel`, 'POST'); await load() })}>Cancel order</button>}</div></>
}

export function Genie() {
  const list = useGet('/agent/conversations'), a = useAct()
  const cart = useGet('/cart')
  const profile = useGet('/profile')
  const [cid, setCid] = useState<string | null>(null), [msgs, setMsgs] = useState<J[]>([]), [pending, setPending] = useState<J>(), [text, setText] = useState('')

  const send = (path: string, body: J, said: string) => a.run(async () => {
    setMsgs(m => [...m, { role: 'user', message: said }]); setPending(undefined)
    const r = await api(path, 'POST', body)
    setCid(r.conversation_id)
    setPending(r.pending)
    setMsgs(m => [...m, { role: 'assistant', ...r }])
    await list.load()
    await cart.load()
  })

  const open = (id: string) => { setCid(id || null); setMsgs([]); setPending(undefined); if (id) a.run(async () => { const h = await api('/agent/conversations/' + id); setMsgs(h.messages); setPending(h.pending) }) }

  const newChat = () => {
    setCid(null)
    setMsgs([])
    setPending(undefined)
    setText('')
  }

  return <section className="genie-app">
    <aside className="genie-sidebar">
      <Link to="/genie" className="sidebar-brand">
        <span className="logo-mark">t</span>
        <span>Twiggy<span className="logo-light"> genie</span></span>
      </Link>

      <button type="button" className="sidebar-new-chat" onClick={newChat}>
        <span>＋</span> New chat
      </button>

      <div className="sidebar-label">YOUR SPACE</div>
      <nav className="sidebar-links">
        <Link to="/explore"><span>⌕</span> Explore food</Link>
        <Link to="/cart">
          <span>▢</span> Your basket
          <b>{cart.data?.items?.reduce((n: number, item: J) => n + item.quantity, 0) || 0}</b>
        </Link>
        <Link to="/orders"><span>◷</span> Your orders</Link>
        <Link to="/account"><span>⚙</span> Preferences</Link>
      </nav>

      <div className="sidebar-label recent-label">RECENT CHATS</div>
      <div className="sidebar-history">
        {list.data?.length ? list.data.map((c: J) => (
          <button
            type="button"
            key={c.conversation_id}
            className={cid === c.conversation_id ? 'history-item active' : 'history-item'}
            onClick={() => open(c.conversation_id)}
          >
            {c.title}
          </button>
        )) : <p className="history-empty">Your conversations will appear here.</p>}
      </div>

      <div className="sidebar-account">
        <span className="sidebar-user-mark">T</span>
        <span><b>Guest session</b><small>{profile.data?.city || 'Bengaluru'}</small></span>
        <Link to="/account" title="Account preferences">···</Link>
      </div>
    </aside>

    <div className="genie-main">
      <header className="genie-app-header">
        <div><b>Twiggy <span>Genie</span></b><small>AI food ordering assistant</small></div>
        <div className="genie-header-actions">
          <span className="genie-online"><i /> Ready to help</span>
          <button type="button" onClick={newChat}>＋ New chat</button>
        </div>
      </header>

      <div className="genie-stage">
        <div className="genie-layout">
          <section className="chat-panel">
            <div className="chat-head">
              <div className="genie-avatar">✦</div>
              <div><b>Genie</b><small><i /> Ready to help</small></div>
              <span className="secure-label">Your preferences are applied</span>
            </div>
            <div className={msgs.length === 0 ? 'chat-body chat-body-empty' : 'chat-body'}>
              {msgs.length === 0 && (
                <div className="welcome">
                  <div className="welcome-icon">✦</div>
                  <h2>What are you craving today?</h2>
                  <p>Find food, build your basket and order with AI.</p>
                  <div className="suggestions">
                    {[
                      'Spicy vegetarian food under ₹300',
                      'Show me the best pizza',
                      'Jain food without onion or garlic',
                    ].map(s => (
                      <button type="button" className="suggestion" key={s} onClick={() => setText(s)}>
                        {s}<span>↗</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {msgs.map((m, n) => (
                <div key={n} className={'chat-message ' + m.role}>
                  <div className="message-avatar">{m.role === 'user' ? 'You' : '✦'}</div>
                  <div className="message-content">
                    <div className="message-bubble">{m.message}</div>
                    {m.data?.map((c: J, k: number) => (
                      <div className="tool-result" key={k}>
                        <div className="tool-label"><span>✓</span> {c.tool?.replace(/_/g, ' ')}</div>
                        <div className="tool-cards">
                          {c.tool === 'search_restaurants' && c.result.items?.slice(0, 3).map((r: J) => (
                            <Link className="tool-card" to={'/r/' + r.id} key={r.id}>
                              <b>{r.name}</b><small>★ {r.rating} · {r.estimated_eta_minutes ?? '—'} min</small>
                            </Link>
                          ))}
                          {c.tool === 'get_menu' && c.result.dishes?.slice(0, 3).map((d: J) => (
                            <div className="tool-card" key={d.id}><b>{d.name}</b><small>₹{d.price}</small></div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
              {a.busy && <div className="thinking"><span /> Genie is finding the good stuff…</div>}
              {pending && !pending.high_value && (
                <div className="confirm-card">
                  <div><b>Your order is ready to go</b><small>Review your cart, then confirm when you’re happy.</small></div>
                  <button
                    disabled={a.busy}
                    onClick={() => send('/agent/confirm', {
                      conversation_id: cid,
                      preview_id: pending.preview_id,
                    }, 'Confirm order')}
                  >
                    Confirm order <span>→</span>
                  </button>
                </div>
              )}
            </div>
            <State error={a.error} />
            <form className="chat-composer" onSubmit={e => {
              e.preventDefault()
              if (text.trim() && !a.busy) {
                send('/agent/chat', { conversation_id: cid, message: text }, text)
                setText('')
              }
            }}>
              <input
                aria-label="Message"
                value={text}
                maxLength={2000}
                onChange={e => setText(e.target.value)}
                placeholder="Tell Genie what you’re craving…"
              />
              <button aria-label="Send message" disabled={a.busy || !text.trim()}>↑</button>
              <small>Genie checks your diet and allergens before recommending.</small>
            </form>
          </section>

          <aside className="genie-side">
            <section className="side-card cart-preview">
              <div className="side-title">
                <div><span className="eyebrow">ORDER PREVIEW</span><h3>Your basket</h3></div>
                <Link to="/cart">Edit ↗</Link>
              </div>
              {cart.data?.items?.length ? <>
                {cart.data.items.slice(0, 3).map((i: J) => (
                  <div className="mini-item" key={i.dish_id}>
                    <span className="mini-emoji">🍽</span>
                    <div><b>{i.name}</b><small>Qty {i.quantity}</small></div>
                    <strong>₹{i.line_total}</strong>
                  </div>
                ))}
                <div className="side-total"><span>Subtotal</span><b>₹{cart.data.subtotal}</b></div>
                <div className="side-total"><span>Delivery</span><b>₹{cart.data.delivery_fee}</b></div>
                <div className="side-total grand-total"><span>Total</span><b>₹{cart.data.payable_total}</b></div>
                <Link to="/cart" className="side-action">View basket <span>→</span></Link>
              </> : <div className="empty-basket">
                <span>🥡</span>
                <p>Your basket is waiting for something delicious.</p>
                <Link to="/explore">Explore restaurants</Link>
              </div>}
            </section>
            <section className="side-card safety-card">
              <span className="safety-icon">♡</span>
              <div>
                <b>Made for you</b>
                <p>Genie follows your diet and allergen preferences from your profile.</p>
                <Link to="/account">Manage preferences ↗</Link>
              </div>
            </section>
          </aside>
        </div>
      </div>
    </div>
  </section>
}
