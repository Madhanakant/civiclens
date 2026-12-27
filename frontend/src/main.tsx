import '@fontsource-variable/inter'
import '@fontsource-variable/manrope'
import { StrictMode, Suspense, lazy, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import { Alert, Loading } from './components/ui'
import './index.css'
import type { Role } from './lib/api'
import { AuthProvider, useAuth } from './lib/hooks'
import Auth from './pages/Auth'
import Authority from './pages/Authority'
import Dashboard from './pages/Dashboard'
import Landing from './pages/Landing'
import MapPage from './pages/MapPage'
import Profile from './pages/Profile'
import ReportDetail from './pages/ReportDetail'
import Submit from './pages/Submit'

const Analytics = lazy(() => import('./pages/Analytics'))
const Admin = lazy(() => import('./pages/Admin'))

// This only controls what is shown. The API enforces every permission itself.
function Guard({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  if (roles && !roles.includes(user.role)) return <Alert>You do not have access to this page.</Alert>
  return children
}

function App() {
  const { ready } = useAuth()
  if (!ready) return <Loading />
  const staff: Role[] = ['officer', 'admin']
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Auth key="l" mode="login" />} />
        <Route path="/register" element={<Auth key="r" mode="register" />} />
        <Route element={<Layout />}>
          <Route path="/map" element={<MapPage />} />
          <Route path="/dashboard" element={<Guard><Dashboard /></Guard>} />
          <Route path="/report" element={<Guard><Submit /></Guard>} />
          <Route path="/reports/:id" element={<Guard><ReportDetail /></Guard>} />
          <Route path="/profile" element={<Guard><Profile /></Guard>} />
          <Route path="/authority" element={<Guard roles={staff}><Authority /></Guard>} />
          <Route path="/analytics" element={<Guard roles={staff}><Analytics /></Guard>} />
          <Route path="/admin" element={<Guard roles={['admin']}><Admin /></Guard>} />
          <Route path="*" element={<div className="card">Page not found. <Link className="text-accent-700 underline" to="/">Go home</Link></div>} />
        </Route>
      </Routes>
    </Suspense>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><BrowserRouter><AuthProvider><App /></AuthProvider></BrowserRouter></StrictMode>,
)
