import type { ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { token } from './api'
import { Landing } from './landing'
import { Genie } from './genie'
import { AuthPage } from './auth'
import { Account } from './account'
import './styles.css'

function Protected({ children }: { children: ReactNode }) {
  const loc = useLocation()
  if (token.get()) return <>{children}</>
  return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />
}

function App() {
  return <Routes>
    <Route path="/" element={<Landing />} />
    <Route path="/login" element={<AuthPage />} />
    <Route path="/genie" element={<Protected><main className="chat-app-main"><Genie /></main></Protected>} />
    <Route path="/account" element={<Protected><Account /></Protected>} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
}

createRoot(document.getElementById('root')!).render(<HashRouter><App /></HashRouter>)
