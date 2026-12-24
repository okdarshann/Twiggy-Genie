import { createRoot } from 'react-dom/client'
import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { api, token } from './api'
import { Landing } from './landing'
import { Genie } from './genie'
import './styles.css'

function App() {
  return <Routes>
    <Route path="/" element={<Landing />} />
    <Route path="/genie" element={<main className="chat-app-main"><Genie /></main>} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
}

async function boot() {
  const root = createRoot(document.getElementById('root')!)

  if (!token.get()) {
    try {
      const response = await api('/eval/token', 'POST', {
        diet: 'veg', allergens: [], city: 'Bengaluru', budget: 500,
      })
      if (typeof response.token !== 'string' || !response.token) {
        throw new Error('The guest session response did not include a token.')
      }
      token.set(response.token)
    } catch (error) {
      console.error('Guest session failed', error)
    }
  }

  root.render(<HashRouter><App /></HashRouter>)
}

void boot()
