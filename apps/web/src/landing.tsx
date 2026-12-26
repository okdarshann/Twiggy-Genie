import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { token } from './api'
import './landing.css'
import { GenieOrb } from './GenieOrb'
import { UserMenu } from './usermenu'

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
  const [signedIn, setSignedIn] = useState(() => Boolean(token.get()))
  const [city, setCity] = useState(CITIES[0])
  const [q, setQ] = useState('')
  const [scrollProgress, setScrollProgress] = useState(0)

  useEffect(() => {
    const updateScrollProgress = () => {
      const scrollRoot = document.scrollingElement ?? document.documentElement
      const maxScroll = scrollRoot.scrollHeight - window.innerHeight
      const progress = maxScroll > 0 ? scrollRoot.scrollTop / maxScroll : 0
      setScrollProgress(Math.min(1, Math.max(0, progress)))
    }

    updateScrollProgress()
    window.addEventListener('scroll', updateScrollProgress, { passive: true })
    window.addEventListener('resize', updateScrollProgress)

    return () => {
      window.removeEventListener('scroll', updateScrollProgress)
      window.removeEventListener('resize', updateScrollProgress)
    }
  }, [])

  const ringLength = 2 * Math.PI * 52
  const ask = (what: string, where = city) => nav('/genie?' + new URLSearchParams({ q: `${what} in ${where}` }))
  const search = (e: FormEvent) => { e.preventDefault(); ask(q.trim() || 'Food') }

  return <div className="lp">
    <section className="lp-hero lp-hero-home">
      <header className="lp-wrap lp-nav">
        <span className="lp-logo">
          <img src="/assets/twiggy-logo.png" alt="" />
          Twiggy
        </span>

        <nav className="lp-home-links" aria-label="Main navigation">
          <button type="button" onClick={() => jump('cities')}>Cities</button>
          {token.get()
            ? <UserMenu />
            : <button type="button" onClick={() => nav('/login', { state: { from: '/' } })}>Sign in</button>}
          <Link to="/genie" className="lp-btn lp-spark">Ask Genie</Link>
        </nav>
      </header>

      <img className="lp-food lp-food-burger" src="/assets/landing/burger-hero.webp" alt="" />
      <img className="lp-food lp-food-pizza" src="/assets/landing/pizza-hero.webp" alt="" />

      <div className="lp-wrap lp-home-content">
        <div className="lp-home-heading">
          <span className="lp-home-tag">✦ MEET TWIGGY GENIE · AI FOOD ASSISTANT</span>
          <h1>
            Craving something tasty?
            <span> Twiggy Genie serves it.</span>
          </h1>
          <p>
            Tell Genie what you’re craving. It finds the dishes, fills your cart
            and orders only when you say yes.
          </p>
        </div>

        <Link to="/genie" className="lp-voice">
          <span aria-hidden="true">🎙️</span>
          <span><b>Just tell Genie. Genie places your order.</b> Speak your craving, hear the total, say “yes”.</span>
          <em>
            Try voice
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M5 12h14M13 6l6 6-6 6" />
            </svg>
          </em>
        </Link>

        <form className="lp-search lp-home-search" onSubmit={search}>
          <CityPicker value={city} onChange={setCity} />

          <div className="lp-home-query">
            <input
              type="search"
              aria-label="Search restaurant, food or groceries"
              placeholder="Search for restaurant, food or more"
              value={q}
              onChange={e => setQ(e.target.value)}
            />
            <button type="submit" aria-label="Search">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="10.8" cy="10.8" r="6.8" fill="none" stroke="currentColor" strokeWidth="2" />
                <path d="m16 16 5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
              </svg>
            </button>
          </div>
        </form>

        <div className="lp-home-services">
          <Link to="/genie" className="lp-home-card lp-card-food">
            <div className="lp-home-card-content">
              <h2>FOOD DELIVERY</h2>
              <p>FROM RESTAURANTS</p>
              <span className="lp-home-card-tag">Discover delicious food</span>
            </div>
            <div className="lp-home-card-image" style={img('food')} aria-hidden="true" />
            <span className="lp-home-card-arrow" aria-hidden="true">→</span>
          </Link>

          <Link to="/genie" className="lp-home-card lp-card-grocery">
            <div className="lp-home-card-content">
              <h2>GROCERIES</h2>
              <p>FRESH EVERYDAY ESSENTIALS</p>
              <span className="lp-home-card-tag">Coming soon</span>
            </div>
            <div className="lp-home-card-image" style={img('grocery')} aria-hidden="true" />
            <span className="lp-home-card-arrow" aria-hidden="true">→</span>
          </Link>

          <Link to="/genie" className="lp-home-card lp-card-dineout">
            <div className="lp-home-card-content">
              <h2>DINE OUT</h2>
              <p>EXPLORE LOCAL RESTAURANTS</p>
              <span className="lp-home-card-tag">Explore your favourites</span>
            </div>
            <div className="lp-home-card-image" style={img('restaurant-1')} aria-hidden="true" />
            <span className="lp-home-card-arrow" aria-hidden="true">→</span>
          </Link>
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

<Link to="/genie" className="lp-orb" aria-label="Ask Twiggy Genie">
  <svg className="lp-orb-progress" viewBox="0 0 112 112" aria-hidden="true">
    <circle className="lp-orb-progress-track" cx="56" cy="56" r="52" />
    <circle
      className="lp-orb-progress-value"
      cx="56"
      cy="56"
      r="52"
      strokeDasharray={ringLength}
      strokeDashoffset={ringLength * (1 - scrollProgress)}
    />
  </svg>
  <GenieOrb />
</Link>
    <footer className="lp-footer">
      <div className="lp-wrap">
        <div><span className="lp-logo"><img src="/assets/twiggy-logo.png" alt="" />Twiggy</span><p>© {new Date().getFullYear()} Twiggy</p></div>
        <div><h3>Order</h3><Link to="/genie">Ask Genie</Link></div>
        <div><h3>Credits</h3><a href="/assets/landing/CREDITS.txt">Photo credits</a></div>
      </div>
    </footer>
  </div>
}
