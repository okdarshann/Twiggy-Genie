import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, useGet, useAct, J } from './api'
import { UserMenu } from './usermenu'
import { Details } from './addresses'
import './account.css'

const ALLERGENS = ['dairy', 'gluten', 'soy', 'peanut', 'tree_nut', 'egg', 'shellfish']
const DIETS = [['veg', 'Vegetarian'], ['jain', 'Jain'], ['eggetarian', 'Eggetarian'], ['nonveg', 'Non-veg']]
const STAGES = [['PLACED', 'Placed'], ['ACCEPTED', 'Accepted'], ['PREPARING', 'Preparing'],
  ['OUT_FOR_DELIVERY', 'Out for delivery'], ['DELIVERED', 'Delivered']]

export function Account() {
  const [query] = useSearchParams()
  const orders = query.get('tab') === 'orders'
  return <>
    <header className="acc-top"><div>
      <Link to="/" className="acc-logo"><img src="/assets/twiggy-logo.png" alt="" />Twiggy</Link>
      <Link to="/" className="acc-home">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M19 12H5M11 6l-6 6 6 6" />
        </svg>
        Back to home
      </Link>
      <UserMenu />
    </div></header>
    <main className="acc">
      <nav aria-label="Account">
        <Link to="/account" className={orders ? '' : 'on'} aria-current={orders ? undefined : 'page'}>My profile</Link>
        <Link to="/account?tab=orders" className={orders ? 'on' : ''} aria-current={orders ? 'page' : undefined}>My orders</Link>
      </nav>
      {orders ? <Orders /> : <Profile />}
    </main>
  </>
}

function Profile() {
  const { data, error } = useGet('/profile'), me = useGet('/auth/me').data, a = useAct()
  const [saved, setSaved] = useState(false)
  if (!data) return <p>{error || 'Loading…'}</p>

  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    setSaved(false)
    a.run(async () => {
      await api('/profile', 'PATCH', {
        diet: f.get('diet'), allergens: f.getAll('allergens'),
        default_budget: f.get('budget') || null,
      })
      setSaved(true)
    })
  }
  const options = [...new Set([...ALLERGENS, ...data.allergens])] as string[]

  return <div className="pf-layout">
    <Details me={me} />

    <form className="pf" onSubmit={save} onChange={() => setSaved(false)}>
      <section>
        <div><h2 id="pf-diet">Diet</h2><p>Genie only suggests dishes that match this.</p></div>
        <div className="pf-chips" role="radiogroup" aria-labelledby="pf-diet">
          {DIETS.map(([value, text]) => <label key={value}>
            <input type="radio" name="diet" value={value} defaultChecked={(data.diet ?? 'veg') === value} />{text}
          </label>)}
        </div>
      </section>

      <section>
        <div><h2 id="pf-allergy">Allergies</h2><p>Select all that apply. Please also check ingredients with the restaurant.</p></div>
        <div className="pf-chips" role="group" aria-labelledby="pf-allergy">
          {options.map(x => <label key={x}>
            <input type="checkbox" name="allergens" value={x} defaultChecked={data.allergens.includes(x)} />
            {x.charAt(0).toUpperCase() + x.slice(1).replace('_', ' ')}
          </label>)}
        </div>
      </section>

      <section>
        <div><h2 id="pf-budget">Default budget</h2><p>Your usual spending limit per order. Optional.</p></div>
        <div className="pf-money">
          <span aria-hidden="true">₹</span>
          <input name="budget" type="number" min={1} step="0.01" placeholder="e.g. 300"
            aria-labelledby="pf-budget" defaultValue={data.default_budget ?? ''} />
        </div>
      </section>

      <footer>
        {a.error && <p role="alert">{a.error}</p>}
        {saved && <p role="status">✓ Changes saved</p>}
        <button disabled={a.busy}>{a.busy ? 'Saving…' : 'Save changes'}</button>
      </footer>
    </form>
  </div>
}

const stamp = (value: string) =>
  new Date(value).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'medium' })

function Orders() {
  const [page, setPage] = useState(1)
  const { data, error, load } = useGet(`/orders?page=${page}&page_size=10`), a = useAct()
  const [confirmId, setConfirmId] = useState('')
  if (!data) return <p>{error || 'Loading…'}</p>
  if (!data.items.length) return <div className="ord-empty">
    <h1>No orders yet</h1><p>Your orders will show up here.</p>
    <Link to="/genie">Order with Genie</Link>
  </div>

  const cancel = (id: string) => a.run(async () => {
    await api(`/orders/${id}/cancel`, 'POST')
    setConfirmId('')
    await load()
  })

  return <>
    <header className="ord-title">
      <h1>My orders</h1>
      <button type="button" onClick={load}>Refresh status</button>
    </header>
    {(a.error || error) && <p role="alert">{a.error || error}</p>}

    {data.items.map((o: J) => {
      const step = STAGES.findIndex(([key]) => key === o.status)
      return <article className="ord" key={o.order_id}>
        <header>
          <div>
            <h2>{o.restaurant.name}</h2>
            <p>Ordered on {stamp(o.created_at)} · #{o.order_id.slice(0, 8)}</p>
          </div>
          <span className={`ord-badge ${o.status.toLowerCase()}`}>{STAGES[step]?.[1] ?? 'Cancelled'}</span>
        </header>

        {step >= 0 && o.status !== 'DELIVERED' && <ol className="ord-steps">
          {STAGES.map(([key, text], n) =>
            <li key={key} className={n <= step ? 'done' : ''} aria-current={n === step ? 'step' : undefined}>{text}</li>)}
        </ol>}

        <ul className="ord-items">
          {o.items.map((i: J, n: number) =>
            <li key={n}><span>{i.quantity} × {i.name}</span><span>₹{i.line_total}</span></li>)}
          <li className="sub"><span>Delivery fee</span><span>₹{o.delivery_fee}</span></li>
          <li className="total"><span>Total</span><span>₹{o.total}</span></li>
        </ul>

        {o.can_cancel && (
          <>
            <footer>
              {o.history && o.history.length > 0 && (
                <details className="ord-log">
                  <summary>Order timeline</summary>
                  <ul>
                    {o.history.map((h: J, n: number) =>
                      <li key={n}><span>{STAGES.find(([key]) => key === h.to_status)?.[1] ?? 'Cancelled'}</span><time dateTime={h.occurred_at}>{stamp(h.occurred_at)}</time></li>)}
                  </ul>
                </details>
              )}
              {confirmId === o.order_id ? <>
                <span>Cancel this order?</span>
                <button type="button" onClick={() => setConfirmId("")}>Keep order</button>
                <button type="button" className="danger" disabled={a.busy} onClick={() => cancel(o.order_id)}>
                  {a.busy ? 'Cancelling…' : 'Yes, cancel'}
                </button>
              </> : <button type="button" onClick={() => setConfirmId(o.order_id)}>Cancel order</button>}
            </footer>
          </>
        )}
      </article>
    })}

    {data.total_pages > 1 && <div className="ord-pages">
      <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
      <span>Page {page} of {data.total_pages}</span>
      <button type="button" disabled={page >= data.total_pages} onClick={() => setPage(page + 1)}>Next</button>
    </div>}
  </>
}
