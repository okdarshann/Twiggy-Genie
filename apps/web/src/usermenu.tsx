import { useState } from 'react'
import { Link } from 'react-router-dom'
import { token, useGet } from './api'
import './account.css'

export function UserMenu() {
  const [open, setOpen] = useState(false)
  const { data } = useGet('/auth/me')
  const name: string = data?.display_name ?? 'Account'

  return <div className="um" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}
    onKeyDown={e => { if (e.key === 'Escape') setOpen(false) }}>
    <button type="button" className="um-btn" aria-expanded={open} aria-label={`Account: ${name}`} onClick={e => { e.currentTarget.focus(); setOpen(!open) }}>
      <i>{name[0].toUpperCase()}</i>{name.split(' ')[0]} ▾
    </button>
    {open && <div className="um-list">
      <div><b>{name}</b><small>{data?.email}</small></div>
      <Link to="/account">My profile</Link>
      <Link to="/account?tab=orders">My orders</Link>
      <button type="button" onClick={() => token.clear()}>Sign out</button>
    </div>}
  </div>
}
