import { useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter, Link, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { api, token, useGet } from './api'
import { Home, Menu, Cart } from './shop'
import { Login, Account, Checkout, Orders, Order, Genie } from './account'
import './styles.css'

function App() {
  const profile = useGet('/profile')
  const cart = useGet('/cart')
  const { pathname } = useLocation()
  const isGenie = pathname === '/' || pathname === '/genie'

  useEffect(() => {
    const refreshCart = () => { void cart.load() }
    addEventListener('cart', refreshCart)
    return () => removeEventListener('cart', refreshCart)
  }, [cart.load])

  const count = cart.data?.items?.reduce(
    (sum: number, item: { quantity: number }) => sum + item.quantity, 0
  ) ?? 0

  return <>
    {!isGenie && <>
      <header className="topbar">
        <Link to="/genie" className="logo">
          <span className="logo-mark">t</span>
          <span>Twiggy<span className="logo-light"> genie</span></span>
        </Link>
        <Link to="/account" className="location">
          <span className="location-icon">⌖</span>
          <span><small>DELIVERING TO</small><b>{profile.data?.city || 'Set your location'}</b></span>
          <span className="chevron">⌄</span>
        </Link>
        <Link to="/cart" className="cart"><span>Bag</span><b>{count}</b></Link>
      </header>

      <nav className="main-nav">
        <div className="nav-inner">
          <NavLink to="/explore">Explore</NavLink>
          <NavLink to="/genie">Genie AI <span className="sparkle">✦</span></NavLink>
          <NavLink to="/orders">Your orders</NavLink>
          <NavLink to="/account">Account</NavLink>
        </div>
      </nav>
    </>}

    <main className={isGenie ? 'chat-app-main' : 'app-main'}>
      <Routes>
        <Route path="/" element={<Genie />} />
        <Route path="/genie" element={<Genie />} />
        <Route path="/explore" element={<Home />} />
        <Route path="/r/:id" element={<Menu />} />
        <Route path="/cart" element={<Cart />} />
        <Route path="/checkout" element={<Checkout />} />
        <Route path="/orders" element={<Orders />} />
        <Route path="/orders/:id" element={<Order />} />
        <Route path="/account" element={<Account />} />
        <Route path="*" element={<Genie />} />
      </Routes>
    </main>
  </>
}

async function boot() {
  const root = createRoot(document.getElementById('root')!)

  try {
    if (!token.get()) {
      if (!import.meta.env.DEV) {
        root.render(<main><Login /></main>)
        return
      }
      const response = await api('/eval/token', 'POST', {
        diet: 'veg',
        allergens: [],
        city: 'Bengaluru',
        budget: 500,
      })
      if (typeof response.token !== 'string' || !response.token) {
        throw new Error('The guest session response did not include a token.')
      }
      token.set(response.token)
    }

    root.render(<HashRouter><App /></HashRouter>)
  } catch (error) {
    const message = error instanceof Error ? error.message : 'An unknown error occurred.'
    root.render(
      <div className="startup-error">
        <h2>Genie could not start</h2>
        <p>{message}</p>
        <button onClick={() => location.reload()}>Try again</button>
      </div>
    )
  }
}

void boot()
