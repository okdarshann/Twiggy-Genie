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
    <button onClick={token.clear}>Sign out</button></>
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
  return <><h1>Orders</h1><State error={error} loading={!data} />{data?.total === 0 && <p>No orders yet. <Link to="/">Find food</Link></p>}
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
  const [cid, setCid] = useState<string | null>(null), [msgs, setMsgs] = useState<J[]>([]), [pending, setPending] = useState<J>(), [text, setText] = useState('')
  const send = (path: string, body: J, said: string) => a.run(async () => {
    setMsgs(m => [...m, { role: 'user', message: said }]); setPending(undefined)
    const r = await api(path, 'POST', body); setCid(r.conversation_id); setPending(r.pending); setMsgs(m => [...m, { role: 'assistant', ...r }]); list.load() })
  const open = (id: string) => { setCid(id || null); setMsgs([]); setPending(undefined); if (id) a.run(async () => { const h = await api('/agent/conversations/' + id); setMsgs(h.messages); setPending(h.pending) }) }
  return <><h1>Genie</h1><select aria-label="Conversation" value={cid ?? ''} disabled={a.busy} onChange={e => open(e.target.value)}><option value="">New conversation</option>{list.data?.map((c: J) => <option key={c.conversation_id} value={c.conversation_id}>{c.title}</option>)}</select>
    {msgs.map((m, n) => <div key={n} className={'msg ' + m.role}>{m.message}
      {m.data?.map((c: J, k: number) => <div className="grid" key={k}>
        {c.tool === 'search_restaurants' && c.result.items?.map((r: J) => <Link className="card" to={'/r/' + r.id} key={r.id}>{r.name}<br />★ {r.rating}</Link>)}
        {c.tool === 'get_menu' && c.result.dishes?.map((d: J) => <div className="card" key={d.id}>{d.name}<br />₹{d.price}</div>)}</div>)}</div>)}
    {a.busy && <p className="skeleton">Genie is working</p>}<State error={a.error} />
    {pending && !pending.high_value && <button disabled={a.busy} onClick={() => send('/agent/confirm', { conversation_id: cid, preview_id: pending.preview_id }, 'Confirm order')}>Confirm order</button>}
    <form className="row" onSubmit={e => { e.preventDefault(); if (text.trim() && !a.busy) { send('/agent/chat', { conversation_id: cid, message: text }, text); setText('') } }}>
      <input aria-label="Message" value={text} maxLength={2000} onChange={e => setText(e.target.value)} placeholder="Find vegetarian restaurants in Pune" /><button disabled={a.busy}>Send</button></form></>
}
