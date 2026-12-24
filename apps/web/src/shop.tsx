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
    <section className="hero"><div className="hero-copy"><span className="eyebrow">GOOD FOOD, GOOD MOOD</span><h1>What sounds<br/>good today?</h1><p>Find your next favourite, or let Genie find it for you.</p><Link to="/genie" className="hero-cta">Ask Genie <span>↗</span></Link></div><div className="hero-art" aria-hidden="true"><span className="hero-orbit orbit-one"/><span className="hero-orbit orbit-two"/><span className="hero-plate"><span>🍜</span></span><span className="hero-spark">✦</span><span className="hero-leaf">✳</span></div><label className="search-box"><span>⌕</span><input aria-label="Search" placeholder="Search restaurants or cuisines" value={q} onChange={e => setQ(e.target.value)} /><kbd>⌘ K</kbd></label></section>
    <div className="section-heading"><div><span className="eyebrow">MADE FOR YOUR CRAVINGS</span><h2>Find your kind of food</h2></div><span className="subtle">A little something for every mood</span></div>
    <div className="filter-bar">
      <select aria-label="City" value={f.city ?? p?.city ?? ''} onChange={set('city')}><option value="">City</option>{CITIES.map(c => <option key={c}>{c}</option>)}</select>
      <input aria-label="Cuisine" placeholder="Cuisine" onBlur={set('cuisine')} onKeyDown={e => e.key === 'Enter' && e.currentTarget.blur()} />
      <select aria-label="Rating" onChange={set('min_rating')}><option value="">Any rating</option><option value="3.5">3.5+</option><option value="4">4+</option></select>
      <select aria-label="Delivery time" onChange={set('max_eta_minutes')}><option value="">Any time</option><option value="30">30 min</option><option value="45">45 min</option></select>
      <label><input type="checkbox" onChange={set('veg_only')} /> Veg</label>
      <label><input type="checkbox" onChange={set('include_closed')} /> Show closed</label>
    </div>
    <State error={error} loading={!data} />
    {list?.length === 0 && <p>No restaurants match. Clear the search or a filter.</p>}
    <div className="grid restaurant-grid">{list?.map((r: J, index: number) => <Link key={r.id} to={'/r/' + r.id} className={'card restaurant-card' + (r.is_accepting_orders ? '' : ' closed')}>
      <div className={'tile food-tile food-tile-' + (index % 5)}><span className="food-emoji">{['🍛','🥗','🍜','🍕','🥘'][index % 5]}</span><span className="food-tag">{r.cuisine}</span>{!r.is_accepting_orders && <span className="closed-tag">Closed</span>}</div><div className="restaurant-info"><div><h3>{r.name}</h3><p>{r.cuisine}</p></div><span className="rating">★ {r.rating}</span></div>
      <div className="restaurant-meta"><span>◷ {r.estimated_eta_minutes ?? '—'} min</span><span>{'₹'.repeat(r.price_band)}<span className="muted-price"> · {r.is_accepting_orders ? 'Open now' : 'Closed'}</span></span></div></Link>)}</div>
  </>
}

export function Menu() {
  const { id } = useParams(), { data, error } = useGet(`/restaurants/${id}/menu`)
  const [q, setQ] = useState(''), a = useAct()
  if (!data) return <State error={error} loading />
  const r = data.restaurant
  return <><Link to="/explore" className="back-link">← Back to restaurants</Link><section className="menu-hero"><span className="menu-icon">🍽</span><div><span className="eyebrow">{r.city} · {r.cuisine}</span><h1>{r.name}</h1><p>★ {r.rating} <span>·</span> {r.open_hours}</p></div><span className="open-pill">{r.is_accepting_orders ? '● Taking orders' : '● Closed'}</span></section><p className="restaurant-description">{r.description}</p>
    <p className="note">{data.allergen_notice}{data.unverified_allergens.length > 0 && ` Not checked: ${data.unverified_allergens.join(', ')}.`}</p>
    <div className="section-heading menu-heading"><div><span className="eyebrow">FRESH FROM THE KITCHEN</span><h2>Menu</h2></div><input aria-label="Search menu" placeholder="Search this menu" value={q} onChange={e => setQ(e.target.value)} /></div>
    <State error={a.error} />
    {data.dishes.filter((d: J) => d.name.toLowerCase().includes(q.toLowerCase())).map((d: J, index: number) => <div className="line dish-line" key={d.id}><span className={'dish-emoji dish-' + (index % 4)}>{['🥘','🍲','🥗','🍛'][index % 4]}</span>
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
  if (!c.items.length) return <><h1>Your cart is empty</h1><Link to="/explore">Browse restaurants</Link></>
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
