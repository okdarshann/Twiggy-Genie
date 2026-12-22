import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter, Link, NavLink, Route, Routes } from 'react-router-dom'
import { api, token, useGet } from './api'
import { Home, Menu, Cart } from './shop'
import { Login, Account, Checkout, Orders, Order, Genie } from './account'
import './styles.css'

function App() {
  const [count, setCount] = useState(0), city = useGet('/profile').data?.city
  useEffect(() => {
    const f = () => { api('/cart').then(c => setCount(c.items.reduce((s: number, i: any) => s + i.quantity, 0)), () => {}) }
    f(); addEventListener('cart', f); return () => removeEventListener('cart', f)
  }, [])
  return <HashRouter>
    <header><Link to="/" className="logo">Twiggy Genie</Link><Link to="/account">{city || 'Set location'}</Link><Link to="/cart" className="cart">Cart ({count})</Link></header>
    <nav><NavLink to="/">Home</NavLink><NavLink to="/genie">Genie</NavLink><NavLink to="/orders">Orders</NavLink><NavLink to="/account">Account</NavLink></nav>
    <main><Routes><Route path="/" element={<Home />} /><Route path="/r/:id" element={<Menu />} /><Route path="/cart" element={<Cart />} />
      <Route path="/checkout" element={<Checkout />} /><Route path="/orders" element={<Orders />} /><Route path="/orders/:id" element={<Order />} />
      <Route path="/genie" element={<Genie />} /><Route path="/account" element={<Account />} /><Route path="*" element={<Home />} /></Routes></main>
  </HashRouter>
}
createRoot(document.getElementById('root')!).render(token.get() ? <App /> : <main><Login /></main>)
