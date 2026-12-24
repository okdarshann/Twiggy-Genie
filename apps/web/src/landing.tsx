import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import './landing.css'
import { GenieOrb } from './GenieOrb'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const FOODS = ['North Indian', 'South Indian', 'Biryani', 'Pizza', 'Burger', 'Chinese', 'Dessert', 'Street Food']
const GROCERIES = ['Vegetables', 'Fruits', 'Dairy and eggs', 'Rice and atta', 'Masalas', 'Snacks']
const slug = (s: string) => s.toLowerCase().replace(/ /g, '-')
const img = (name: string) => ({ backgroundImage: `url(/assets/landing/${name}.jpg)` })
const jump = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })

function CityPicker({ value, onChange }: { value: string; onChange: (city: string) => void }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const outside = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    addEventListener('pointerdown', outside)
    addEventListener('keydown', escape)
    return () => { removeEventListener('pointerdown', outside); removeEventListener('keydown', escape) }
  }, [])

  return <div className="lp-city" ref={box}>
    <button type="button" className="lp-city-btn" aria-expanded={open} aria-label={`City: ${value}`} onClick={() => setOpen(!open)}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="#c2410c" aria-hidden="true"><path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7Zm0 9.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5Z" /></svg>
      <span>{value}</span>
      <i />
    </button>
    {open && <div className="lp-city-menu">
      {CITIES.map(c => <button type="button" key={c} className={c === value ? 'on' : ''} aria-pressed={c === value}
        onClick={() => { onChange(c); setOpen(false) }}>{c}{c === value && <b>✓</b>}</button>)}
    </div>}
  </div>
}

export function Landing() {
  const nav = useNavigate()
  const [city, setCity] = useState(CITIES[0]), [q, setQ] = useState('')
  const ask = (what: string, where = city) => nav('/genie?' + new URLSearchParams({ q: `${what} in ${where}` }))
  const search = (e: FormEvent) => { e.preventDefault(); ask(q.trim() || 'Food') }

  return <div className="lp">
    <section className="lp-hero">
      <header className="lp-wrap lp-nav">
        <span className="lp-logo"><img src="/assets/twiggy-logo.png" alt="" />Twiggy</span>
        <button type="button" onClick={() => jump('cities')}>Cities</button>
        <button type="button" onClick={() => jump('app')}>Get the app</button>
        <Link to="/genie" className="lp-btn lp-spark">Ask Genie</Link>
      </header>

      <div className="lp-wrap lp-intro">
        <div>
          <h1>Hungry? Tell Twiggy.</h1>
          <p>Tell Genie what you feel like eating, and it will find it for you. No allergens are recorded for the guest profile; verify ingredients with restaurants.</p>
          <form className="lp-search" onSubmit={search}>
            <select aria-label="City" value={city} onChange={e => setCity(e.target.value)}>{CITIES.map(c => <option key={c}>{c}</option>)}</select>
            <input aria-label="Search" placeholder="Restaurant or cuisine" value={q} onChange={e => setQ(e.target.value)} />
            <button>Ask</button>
          </form>
        </div>
        <div className="lp-pic lp-hero-pic" style={img('hero')} />
      </div>

      <div className="lp-wrap lp-services">
        <Link to="/genie" className="lp-service lp-main">
          <div><h2>Food delivery</h2><p>Order from restaurants near you</p></div>
          <div className="lp-pic" style={img('food')} />
        </Link>
        <div className="lp-service">
          <div><h2>Groceries</h2><p>Coming soon</p></div>
          <div className="lp-pic" style={img('grocery')} />
        </div>
      </div>
    </section>

    <section className="lp-wrap">
      <h2>What would you like to eat?</h2>
      <div className="lp-row lp-foods">{FOODS.map(f => <button type="button" key={f} onClick={() => ask(f)}>
        <span className="lp-pic" style={img(slug(f))} />{f}</button>)}</div>
    </section>

    <section className="lp-wrap">
      <h2>Groceries, coming soon</h2>
      <div className="lp-row lp-groceries">{GROCERIES.map(g => <div key={g}>
        <span className="lp-pic" style={img(slug(g))} />{g}</div>)}</div>
    </section>

    <section className="lp-wrap">
      <h2>Restaurants to try</h2>
      <div className="lp-row lp-places">{[1, 2, 3, 4].map(n => <Link to="/genie" key={n}>
        <span className="lp-pic" style={img(`restaurant-${n}`)} />
        <b>Restaurant {n}</b><small>Cuisine and area</small></Link>)}</div>
    </section>

<section className="lp-wrap lp-app lp-ad" id="app">
  <div>
    <h2>Meet Twiggy Genie</h2>
    <p>Say what you’re craving. Genie searches the menus, fills your basket and waits for your yes before ordering.</p>
    <ul>
      <li>Ask in everyday words</li>
      <li>Name your budget</li>
      <li>Confirm before anything is ordered</li>
    </ul>
    <Link to="/genie" className="lp-btn">Try Genie now</Link>
    <small>Works in your browser today. The mobile app is coming soon.</small>
  </div>
  <div className="lp-device" aria-hidden="true">
    <div className="lp-screen">
      <i className="lp-notch" />
      <header><GenieOrb /><b>Twiggy Genie</b></header>
      <p className="me">Spicy veg food under ₹300</p>
      <p>Here’s a tasty pick for you.</p>
      <p className="dish"><b>Paneer wrap</b><span>₹180</span></p>
      <p className="me">Add it to my basket</p>
      <p>Added. Ready to confirm?</p>
      <em>Confirm order</em>
      <div className="lp-type">Message Genie<span>↑</span></div>
    </div>
  </div>
</section>

    <section className="lp-wrap" id="cities">
      <h2>Cities we deliver to</h2>
      <div className="lp-cities">{CITIES.map(c => <button type="button" key={c} onClick={() => ask('Food', c)}>Food delivery in {c}</button>)}</div>
    </section>

<Link to="/genie" className="lp-orb" aria-label="Ask Twiggy Genie"><GenieOrb /></Link>
    <footer className="lp-footer">
      <div className="lp-wrap">
        <div><span className="lp-logo"><img src="/assets/twiggy-logo.png" alt="" />Twiggy</span><p>© {new Date().getFullYear()} Twiggy</p></div>
        <div><h3>Order</h3><Link to="/genie">Ask Genie</Link></div>
        <div><h3>Credits</h3><a href="/assets/landing/CREDITS.txt">Photo credits</a></div>
      </div>
    </footer>
  </div>
}
