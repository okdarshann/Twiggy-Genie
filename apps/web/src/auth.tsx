import { useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, token } from './api'
import './auth.css'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Pune', 'Chennai', 'Hyderabad']
const ALLERGENS = ['dairy', 'gluten', 'soy', 'peanut', 'tree_nut', 'egg', 'shellfish']
const STEPS = ['Your account', 'Food preferences', 'Delivery address']

type SavedAddress = {
  id: string
  label: string
  recipient_name: string
  phone_number: string
  address_line_1: string
  city: string
  state: string
  postal_code: string
  is_default: boolean
}

function getReturnPath(state: unknown) {
  if (typeof state !== 'object' || state === null || !('from' in state)) return '/genie'
  const from = state.from
  return typeof from === 'string' &&
    (from === '/' || from === '/genie' || from.startsWith('/genie?') || from.startsWith('/genie/'))
    ? from
    : '/genie'
}

export function AuthPage() {
  const [signup, setSignup] = useState(false)
  const [step, setStep] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const created = useRef('')
  const nav = useNavigate()
  const from = getReturnPath(useLocation().state)

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (busy) return

    const formElement = e.currentTarget
    const activeStep = signup ? step : 0
    const fields = formElement.querySelectorAll<HTMLInputElement | HTMLSelectElement>(
      `[data-step="${activeStep}"] input, [data-step="${activeStep}"] select`
    )
    for (const field of fields) {
      if (!field.reportValidity()) return
    }

    setError('')
    if (signup && step < STEPS.length - 1) {
      setStep(step + 1)
      return
    }

    const form = new FormData(formElement)
    const value = (key: string) => {
      const entry = form.get(key)
      return typeof entry === 'string' ? entry.trim() : ''
    }
    const email = value('email')
    const passwordEntry = form.get('password')
    const password = typeof passwordEntry === 'string' ? passwordEntry : ''
    const budget = Number(value('budget'))

    setBusy(true)
    try {
      if (signup && (!Number.isFinite(budget) || budget <= 0)) {
        throw new Error('Enter a valid positive budget.')
      }

      if (signup && created.current !== email) {
        await api('/auth/register', 'POST', {
          email,
          password,
          display_name: value('name'),
        })
        created.current = email
      }

      const session = await api('/auth/login', 'POST', { email, password })
      if (typeof session.access_token !== 'string' || !session.access_token) {
        throw new Error('The login response did not include an access token.')
      }
      token.set(session.access_token)

      if (signup) {
        const city = value('city')
        await api('/profile', 'PATCH', {
          diet: value('diet'),
          allergens: form.getAll('allergens').filter((item): item is string => typeof item === 'string'),
          city,
          default_budget: budget,
        })

        const homeAddress = {
          label: 'Home',
          recipient_name: value('name'),
          phone_number: value('phone'),
          address_line_1: value('address'),
          city,
          state: value('state'),
          postal_code: value('pin'),
          is_default: true,
        }
        const addresses: SavedAddress[] = await api('/addresses')
        if (!Array.isArray(addresses)) {
          throw new Error('Could not verify the saved addresses.')
        }
        const existing = addresses.find(address =>
          address.label === homeAddress.label &&
          address.recipient_name === homeAddress.recipient_name &&
          address.phone_number === homeAddress.phone_number &&
          address.address_line_1 === homeAddress.address_line_1 &&
          address.city === homeAddress.city &&
          address.state === homeAddress.state &&
          address.postal_code === homeAddress.postal_code
        )
        if (existing && !existing.is_default) {
          await api(`/addresses/${existing.id}`, 'PATCH', { is_default: true })
        } else if (!existing) {
          await api('/addresses', 'POST', homeAddress)
        }
      }

      nav(from, { replace: true })
    } catch (err) {
      token.clear(false)
      const message = err instanceof Error ? err.message : 'Authentication failed. Please try again.'
      setError(message)
      if (message === 'Email is already registered') setStep(0)
    } finally {
      setBusy(false)
    }
  }

  return <main className="auth">
    <form onSubmit={submit} noValidate>
      <h1>{signup ? 'Create your account' : 'Log in to Twiggy'}</h1>
      {signup && <small>Step {step + 1} of {STEPS.length}: {STEPS[step]}</small>}

      <div data-step="0" hidden={signup && step !== 0}>
        {signup && <label>Name<input name="name" autoComplete="name" required maxLength={100} /></label>}
        <label>Email<input name="email" type="email" autoComplete="email" required /></label>
        <label>
          Password
          <input
            name="password"
            type="password"
            autoComplete={signup ? 'new-password' : 'current-password'}
            required
            minLength={signup ? 8 : 1}
            maxLength={128}
          />
        </label>
      </div>

      {signup && <>
        <div data-step="1" hidden={step !== 1}>
          <label>Diet<select name="diet" defaultValue="veg">
            <option value="veg">Vegetarian</option>
            <option value="jain">Jain</option>
            <option value="eggetarian">Eggetarian</option>
            <option value="nonveg">Non-veg</option>
          </select></label>
          <fieldset>
            <legend>Allergies</legend>
            {ALLERGENS.map(allergen => (
              <label key={allergen}>
                <input type="checkbox" name="allergens" value={allergen} />
                {allergen.replace('_', ' ')}
              </label>
            ))}
          </fieldset>
          <label>Default budget (₹)<input name="budget" type="number" min={1} step="0.01" defaultValue={500} required /></label>
        </div>

        <div data-step="2" hidden={step !== 2}>
          <label>Phone<input name="phone" type="tel" autoComplete="tel" required pattern="\+?[0-9 \-]{7,20}" /></label>
          <label>Address<input name="address" autoComplete="street-address" required maxLength={200} /></label>
          <label>City<select name="city" defaultValue={CITIES[0]}>{CITIES.map(city => <option key={city}>{city}</option>)}</select></label>
          <label>State<input name="state" autoComplete="address-level1" required maxLength={100} /></label>
          <label>PIN code<input name="pin" autoComplete="postal-code" required minLength={3} maxLength={12} /></label>
        </div>
      </>}
      {error && <p role="alert">{error}</p>}
      <button disabled={busy}>
        {busy ? 'Please wait…' : signup && step < STEPS.length - 1 ? 'Next' : signup ? 'Sign up' : 'Log in'}
      </button>
      {signup && step > 0 && <button type="button" className="link" disabled={busy} onClick={() => setStep(step - 1)}>Back</button>}
      <button
        type="button"
        className="link"
        disabled={busy}
        onClick={() => { setSignup(!signup); setStep(0); setError('') }}
      >
        {signup ? 'Already have an account? Log in' : 'New here? Sign up'}
      </button>
      <Link to="/">Back to home</Link>
    </form>
  </main>
}
