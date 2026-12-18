import { useEffect } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import Login from './pages/Login'
import ResetPassword from './pages/ResetPassword'
import OAuthComplete from './pages/OAuthComplete'
import { DataDeletion, Privacy, Terms } from './pages/Legal'
import Dashboard from './pages/Dashboard'
import PostAnalysis from './pages/PostAnalysis'
import Moderation from './pages/Moderation'
import Intelligence from './pages/Intelligence'
import Health from './pages/Health'
import Preferences from './pages/Preferences'
import HistoryPage from './pages/History'
import Accounts from './pages/Accounts'
import SettingsPage from './pages/Settings'

function Protected({ children }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <div className="min-h-screen bg-ink-900 p-8"><Loading label="Restoring session…" /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  return children
}

const TITLES = {
  '/login': 'Sign in', '/register': 'Create account', '/forgot-password': 'Reset password', '/reset-password': 'Reset password',
  '/dashboard': 'Overview', '/analysis': 'Post Analysis', '/moderation': 'Moderation Centre', '/intelligence': 'Harassment Intelligence',
  '/health': 'Community Health', '/history': 'Moderation History', '/preferences': 'Creator Preferences',
  '/accounts': 'Connected Accounts', '/settings': 'Settings', '/privacy': 'Privacy Policy', '/terms': 'Terms of Service',
  '/data-deletion': 'Data Deletion',
}

export default function App() {
  const { pathname } = useLocation()
  useEffect(() => { document.title = TITLES[pathname] ? `${TITLES[pathname]} · MODGUARD` : 'MODGUARD' }, [pathname])
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Login initialTab="register" />} />
      <Route path="/forgot-password" element={<Login initialTab="forgot" />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/oauth/complete" element={<OAuthComplete />} />
      <Route path="/privacy" element={<Privacy />} />
      <Route path="/terms" element={<Terms />} />
      <Route path="/data-deletion" element={<DataDeletion />} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/analysis" element={<PostAnalysis />} />
        <Route path="/moderation" element={<Moderation />} />
        <Route path="/intelligence" element={<Intelligence />} />
        <Route path="/health" element={<Health />} />
        <Route path="/preferences" element={<Preferences />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}
