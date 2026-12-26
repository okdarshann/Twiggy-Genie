import { useState, type FormEvent, type InputHTMLAttributes } from 'react'
import { api, useGet, useAct, J } from './api'

// Same list as SUPPORTED_CITIES in the backend delivery service.
const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']

export const CITY_STATE: Record<string, string> = {
  Bengaluru: 'Karnataka', Mumbai: 'Maharashtra', Delhi: 'Delhi',
  Pune: 'Maharashtra', Chennai: 'Tamil Nadu', Hyderabad: 'Telangana',
}

export function Details({ me }: { me: J }) {
  const list = useGet('/addresses'), a = useAct()
  const [editing, setEditing] = useState<J>(null), [removing, setRemoving] = useState('')
  const all: J[] = list.data ?? []
  const main = all.find(x => x.is_default)

  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const body: J = Object.fromEntries(new FormData(e.currentTarget))
    body.state = CITY_STATE[body.city]
    body.is_default = !all.length || !!editing.is_default || body.is_default === 'on'
    // Stored map coordinates no longer apply once the place changes.
    if (editing.id && (body.city !== editing.city || body.postal_code !== editing.postal_code))
      Object.assign(body, { latitude: null, longitude: null })
    a.run(async () => {
      await api(editing.id ? `/addresses/${editing.id}` : '/addresses', editing.id ? 'PATCH' : 'POST', body)
      await list.load()
      setEditing(null)
    })
  }
  const change = (id: string, method: string, body?: J) => a.run(async () => {
    await api('/addresses/' + id, method, body)
    setRemoving('')
    await list.load()
  })
  const field = (name: string, text: string, props: InputHTMLAttributes<HTMLInputElement> = {}) =>
    <label>{text}<input name={name} defaultValue={editing[name] ?? ''} {...props} /></label>

  return <>
    <aside className="pf-side">
      <span className="pf-avatar" aria-hidden="true">{(me?.display_name ?? 'A')[0].toUpperCase()}</span>
      <h1>{me?.display_name ?? 'Your account'}</h1>
      <dl>
        <div><dt>Email</dt><dd title={me?.email}>{me?.email ?? '—'}</dd></div>
        <div><dt>Mobile number</dt><dd>{main?.phone_number ?? 'Not added yet'}</dd></div>
        <div><dt>Default city</dt><dd>{main?.city ?? 'Not added yet'}</dd></div>
      </dl>
    </aside>

    <section className="ad-card">
      <header>
        <h2>Delivery addresses</h2>
        {!editing && <button type="button" onClick={() => setEditing({})}>Add address</button>}
      </header>
      {(a.error || list.error) && <p role="alert">{a.error || list.error}</p>}
      {!editing && list.data && !all.length && <p className="ad-muted">No saved address yet. You need one to place an order.</p>}

      {!editing && all.map(x => <article key={x.id}>
        <h3>{x.label} {x.is_default && <span>Default</span>}</h3>
        <p>{x.recipient_name}, {x.phone_number}</p>
        <p>{[x.address_line_1, x.address_line_2, x.area, x.city, x.state, x.postal_code].filter(Boolean).join(', ')}</p>
        {x.delivery_instructions && <p className="ad-muted">Note: {x.delivery_instructions}</p>}
        <div className="ad-actions">
          {removing === x.id ? <>
            <span>Delete this address?</span>
            <button type="button" onClick={() => setRemoving('')}>Keep</button>
            <button type="button" disabled={a.busy} onClick={() => change(x.id, 'DELETE')}>Yes, delete</button>
          </> : <>
            <button type="button" onClick={() => setEditing(x)}>Edit</button>
            <button type="button" onClick={() => setRemoving(x.id)}>Delete</button>
            {!x.is_default && <button type="button" disabled={a.busy} onClick={() => change(x.id, 'PATCH', { is_default: true })}>Make default</button>}
          </>}
        </div>
      </article>)}

      {editing && <form key={editing.id ?? 'new'} onSubmit={save}>
        {field('label', 'Save as', { required: true, maxLength: 50, placeholder: 'Home, Work' })}
        {field('recipient_name', 'Recipient name', { required: true, maxLength: 100, autoComplete: 'name' })}
        {field('phone_number', 'Mobile number', { required: true, type: 'tel', pattern: '\\+?[0-9 \\-]{7,20}', autoComplete: 'tel' })}
        {field('address_line_1', 'Flat, building, street', { required: true, maxLength: 200 })}
        {field('address_line_2', 'Address line 2 (optional)', { maxLength: 200 })}
        {field('area', 'Area (optional)', { maxLength: 100 })}
        <label>City<select name="city" required defaultValue={editing.city ?? ''}>
          <option value="" disabled>Select a city</option>
          {CITIES.map(c => <option key={c}>{c}</option>)}
        </select></label>
        {field('postal_code', 'PIN code', { required: true, inputMode: 'numeric', pattern: '[1-9][0-9]{5}', title: '6-digit PIN code' })}
        {field('delivery_instructions', 'Delivery instructions (optional)', { maxLength: 500 })}
        {all.length > 0 && !editing.is_default && <label className="ad-check"><input type="checkbox" name="is_default" />Make this my default address</label>}
        <div className="ad-actions">
          <button type="button" onClick={() => setEditing(null)}>Cancel</button>
          <button disabled={a.busy}>{a.busy ? 'Saving…' : 'Save address'}</button>
        </div>
      </form>}
    </section>
  </>
}
