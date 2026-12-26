import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, useGet, useAct, J } from './api'
import './basket.css'

// The live basket, drawn as a printed bill. On narrow screens it opens from a button.
export function Basket({ cart, onChange }: { cart: J, onChange: () => void }) {
  const [shown, setShown] = useState(false)
  const a = useAct()
  const [preview, setPreview] = useState<J>(), [placed, setPlaced] = useState(false)
  // A preview is stale as soon as the cart changes.
  useEffect(() => { addresses.load(); setPreview(undefined); if (cart?.items.length) setPlaced(false) }, [cart?.version])

  const addresses = useGet('/addresses')
  const items: J[] = cart?.items ?? []
  const to = addresses.data?.find((a: J) => a.is_default)

  const edit = (path: string, method: string, body?: J) => a.run(async () => {
    await api('/cart' + path, method, body)
    onChange()
  })
  const setQty = (i: J, quantity: number) => edit(
    '/items/' + encodeURIComponent(i.dish_id), quantity ? 'PATCH' : 'DELETE', quantity ? { quantity } : undefined)
  const checkout = () => a.run(async () => setPreview(await api('/orders/preview', 'POST', {})))
  const place = () => a.run(async () => {
    await api('/orders/place', 'POST', { confirmation_id: preview.confirmation_id })
    setPreview(undefined); setPlaced(true); onChange()
  })

  return <>
    <button type="button" className="bk-toggle" aria-expanded={shown} onClick={() => setShown(!shown)}>
      {shown ? 'Close basket' : items.length ? `Basket ₹${cart.payable_total}` : 'Basket'}
    </button>
    <aside className={shown ? 'bk shown' : 'bk'} aria-label="Your basket">
      <div className="bk-paper">
        <header>
          <h2>Your bill</h2>
          <p>{cart?.restaurant?.name ?? 'Twiggy Genie'}</p>
        </header>

        {!items.length ? <p className="bk-empty">Your basket is empty. Ask Genie for a dish to start your bill.</p> : <>
          <table>
            <thead><tr><th>Item</th><th>Qty</th><th>Amount</th></tr></thead>
            <tbody>{items.map(i => <tr key={i.dish_id}>
              <td>{i.name}<small>₹{i.unit_price} each{i.price_changed && `, now ₹${i.current_unit_price}`}</small></td>
              <td><span className="bk-qty">
  <button type="button" disabled={a.busy} aria-label={`One less ${i.name}`} onClick={() => setQty(i, i.quantity - 1)}>−</button>
  {i.quantity}
  <button type="button" disabled={a.busy || i.quantity >= 99} aria-label={`One more ${i.name}`} onClick={() => setQty(i, i.quantity + 1)}>+</button>
</span></td>
              <td>₹{i.line_total}</td>
            </tr>)}</tbody>
          </table>
          <dl>
            <div><dt>Item total</dt><dd>₹{cart.subtotal}</dd></div>
            <div><dt>Delivery fee</dt><dd>₹{cart.delivery_fee}</dd></div>
            <div className="bk-total"><dt>To pay</dt><dd>₹{cart.payable_total}</dd></div>
          </dl>
          {items.some(i => i.price_changed) && <p className="bk-note">Some prices changed. The total uses current prices.</p>}
          {cart.remaining_budget != null && <p className="bk-note">Budget left: ₹{cart.remaining_budget}</p>}
          {preview ? <div className="bk-pay">
  <p>Cash on delivery. Arrives in about {preview.preview.eta_minutes} minutes.</p>
  {preview.high_value_approval_required ? <p>This order needs high-value approval and can't be placed here.</p>
    : <button type="button" className="bk-primary" disabled={a.busy} onClick={place}>Place order, ₹{preview.preview.total}</button>}
  <button type="button" onClick={() => setPreview(undefined)}>Back</button>
</div> : <div className="bk-pay">
  <button type="button" className="bk-primary" disabled={a.busy} onClick={checkout}>Checkout</button>
  <button type="button" disabled={a.busy} onClick={() => edit('', 'DELETE')}>Clear bill</button>
</div>}
        </>}
        {a.error && <p role="alert" className="bk-note">{a.error}</p>}
        {placed && <p role="status" className="bk-note">Order placed. <Link to="/account?tab=orders">Track it</Link></p>}
        <footer>
          {to ? <><b>Deliver to {to.label}</b>
            <span>{[to.recipient_name, to.address_line_1, to.area, to.city, to.postal_code].filter(Boolean).join(', ')}</span></>
            : addresses.data && <Link to="/account">Add a delivery address</Link>}
        </footer>
        <Link to="/account?tab=orders" className="bk-track">
          Track your order
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
        </Link>
      </div>
    </aside>
  </>
}
