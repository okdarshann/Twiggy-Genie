import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, useGet, useAct, J } from './api'
export const State = ({ error, loading }: J) => error ? <p role="alert" className="error">{error}</p> : loading ? <p className="skeleton">Loading</p> : null
const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']

export function Home() {
  const [f, setF] = useState<J>({}), [q, setQ] = useState('')
  const p = useGet('/profile').data
  const params = new URLSearchParams({ page_size: '50', ...Object.fromEntries(Object.entries({ city: p?.city, ...f }).filter(([, v]) => v)) as J })
  const { data, error } = useGet('/restaurants?' + params)
  const set = (k: string) => (e: J) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const list = data?.items.filter((r: J) => (r.name + r.cuisine).toLowerCase().includes(q.toLowerCase()))
  return <>
    <section className="hero"><h1>Discover food you’ll love</h1>
      <input aria-label="Search" placeholder="Search restaurants or cuisines" value={q} onChange={e => setQ(e.target.value)} /></section>
    <div className="row">
      <select aria-label="City" value={f.city ?? p?.city ?? ''} onChange={set('city')}><option value="">City</option>{CITIES.map(c => <option key={c}>{c}</option>)}</select>
      <input aria-label="Cuisine" placeholder="Cuisine" onBlur={set('cuisine')} onKeyDown={e => e.key === 'Enter' && e.currentTarget.blur()} />
      <select aria-label="Rating" onChange={set('min_rating')}><option value="">Any rating</option><option value="3.5">3.5+</option><option value="4">4+</option></select>
      <select aria-label="Delivery time" onChange={set('max_eta_minutes')}><option value="">Any time</option><option value="30">30 min</option><option value="45">45 min</option></select>
      <label><input type="checkbox" onChange={set('veg_only')} /> Veg</label>
      <label><input type="checkbox" onChange={set('include_closed')} /> Show closed</label>
    </div>
    <State error={error} loading={!data} />
    {list?.length === 0 && <p>No restaurants match. Clear the search or a filter.</p>}
    <div className="grid">{list?.map((r: J) => <Link key={r.id} to={'/r/' + r.id} className={'card' + (r.is_accepting_orders ? '' : ' closed')}>
      <div className="tile">{r.cuisine}</div><h3>{r.name}</h3>
      <p>★ {r.rating}, {'₹'.repeat(r.price_band)}{r.estimated_eta_minutes != null && `, ${r.estimated_eta_minutes} min`}</p>
      <p>{r.is_accepting_orders ? 'Open' : 'Closed'}</p></Link>)}</div>
  </>
}

export function Menu() {
  const { id } = useParams(), { data, error } = useGet(`/restaurants/${id}/menu`)
  const [q, setQ] = useState(''), a = useAct()
  if (!data) return <State error={error} loading />
  const r = data.restaurant
  return <><h1>{r.name}</h1><p>{r.cuisine}, {r.city}. ★ {r.rating}. {r.open_hours}</p><p>{r.description}</p>
    <p className="note">{data.allergen_notice}{data.unverified_allergens.length > 0 && ` Not checked: ${data.unverified_allergens.join(', ')}.`}</p>
    <input aria-label="Search menu" placeholder="Search this menu" value={q} onChange={e => setQ(e.target.value)} />
    <State error={a.error} />
    {data.dishes.filter((d: J) => d.name.toLowerCase().includes(q.toLowerCase())).map((d: J) => <div className="line" key={d.id}>
      <div><h3>{d.name}</h3><b>₹{d.price}</b><p>{d.veg_type}{d.jain_friendly && ', Jain friendly'}, spice {d.spice_level}/5, ★ {d.rating}</p>
        {d.allergens.length > 0 && <p>Contains {d.allergens.join(', ')}</p>}</div>
      <button disabled={a.busy || !r.is_accepting_orders} onClick={() => a.run(() => api('/cart/items', 'POST', { dish_id: d.id, quantity: 1 }))}>Add</button></div>)}
  </>
}

export function Cart() {
  const { data: c, error, load } = useGet('/cart'), a = useAct(), nav = useNavigate()
  const [budget, setBudget] = useState('')
  const act = (path: string, method: string, body?: J) => a.run(async () => { await api(path, method, body); await load() })
  if (!c) return <State error={error} loading />
  if (!c.items.length) return <><h1>Your cart is empty</h1><Link to="/">Browse restaurants</Link></>
  return <><h1>{c.restaurant.name}</h1><State error={a.error} />
    {c.items.map((i: J) => <div className="line" key={i.dish_id}>
      <div><h3>{i.name}</h3><p>₹{i.current_unit_price} each, ₹{i.line_total}</p>
        {i.price_changed && <p className="error">Price changed from ₹{i.unit_price}</p>}
        {!i.profile_compatible && <p className="error">Conflicts with your diet or allergens. Remove it to continue.</p>}</div>
      <div className="row">
        <button aria-label="Decrease" disabled={a.busy} onClick={() => i.quantity > 1 ? act('/cart/items/' + i.dish_id, 'PATCH', { quantity: i.quantity - 1 }) : act('/cart/items/' + i.dish_id, 'DELETE')}>−</button>{i.quantity}
        <button aria-label="Increase" disabled={a.busy || i.quantity >= 99} onClick={() => act('/cart/items/' + i.dish_id, 'PATCH', { quantity: i.quantity + 1 })}>+</button>
        <button disabled={a.busy} onClick={() => act('/cart/items/' + i.dish_id, 'DELETE')}>Remove</button></div></div>)}
    <p>Subtotal ₹{c.subtotal}<br />Delivery fee ₹{c.delivery_fee}<br /><b>Total ₹{c.payable_total}</b></p>
    {c.active_budget != null && <p>Budget ₹{c.active_budget} ({c.budget_source}), ₹{c.remaining_budget} remaining</p>}
    <div className="row"><input type="number" min="1" aria-label="New budget" placeholder="New budget" value={budget} onChange={e => setBudget(e.target.value)} />
      <button disabled={a.busy || !budget} onClick={() => act('/cart/budget', 'PUT', { budget })}>Set budget</button>
      <button disabled={a.busy} onClick={() => act('/cart', 'DELETE')}>Clear cart</button>
      <button onClick={() => nav('/checkout')}>Checkout</button></div></>
}
