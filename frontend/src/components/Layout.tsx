import { Bell, BarChart3, Building2, FilePlus2, LayoutDashboard, LogOut, Map, Menu, ScanEye, ShieldCheck, UserRound, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { api, when } from '../lib/api'
import { useApi, useAuth } from '../lib/hooks'

export const Brand = () => (
  <Link to="/" className="flex items-center gap-2 font-display text-lg font-extrabold text-white">
    <ScanEye className="text-accent-300" /> CivicLens
  </Link>
)

type Note = { id: number; report_id: number; message: string; is_read: boolean; created_at: string }

function Notifications() {
  const { data, reload } = useApi<Note[]>('/notifications')
  const [open, setOpen] = useState(false)
  useEffect(() => { const t = setInterval(reload, 30000); return () => clearInterval(t) }, [reload])
  const unread = data?.filter((n) => !n.is_read).length ?? 0
  const toggle = async () => {
    setOpen(!open)
    if (!open && unread) { await api('/notifications/read', 'POST').catch(() => {}); setTimeout(reload, 3000) }
  }
  return (
    <div className="relative">
      <button className="btn-secondary relative" onClick={toggle} aria-label={`Notifications, ${unread} unread`} aria-expanded={open}>
        <Bell size={18} />{unread > 0 && <span className="absolute -right-1 -top-1 rounded-full bg-red-600 px-1.5 text-[10px] text-white">{unread}</span>}
      </button>
      {open && (
        <div className="card absolute right-0 z-30 mt-2 max-h-96 w-72 overflow-auto p-2 shadow-xl">
          {!data?.length && <p className="p-3 text-sm text-slate-500">No notifications yet.</p>}
          {data?.map((n) => (
            <Link key={n.id} to={`/reports/${n.report_id}`} onClick={() => setOpen(false)} className={`block rounded-lg p-2.5 text-sm hover:bg-slate-50 ${n.is_read ? '' : 'bg-teal-50 font-semibold'}`}>
              {n.message}<div className="text-xs font-normal text-slate-500">{when(n.created_at)}</div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}

export default function Layout() {
  const { user, signOut } = useAuth()
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => setOpen(false), [pathname])
  const staff = user && user.role !== 'citizen'
  const links = [
    user && { to: '/dashboard', label: 'My reports', icon: LayoutDashboard },
    user && { to: '/report', label: 'Submit report', icon: FilePlus2 },
    { to: '/map', label: 'Issue map', icon: Map },
    staff && { to: '/authority', label: 'Authority desk', icon: Building2 },
    staff && { to: '/analytics', label: 'Analytics', icon: BarChart3 },
    user?.role === 'admin' && { to: '/admin', label: 'Admin panel', icon: ShieldCheck },
    user && { to: '/profile', label: 'Profile', icon: UserRound },
  ].filter((l) => !!l && typeof l === 'object') as { to: string; label: string; icon: typeof Map }[]

  return (
    <div className="min-h-screen lg:pl-60">
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-60 flex-col bg-ink-950 p-4 transition-transform lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="mb-8 flex items-center justify-between"><Brand /><button className="text-white lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu"><X /></button></div>
        <nav className="space-y-1">
          {links.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${isActive ? 'bg-ink-800 text-accent-300' : 'text-slate-300 hover:bg-ink-900'}`}>
              <Icon size={18} />{label}
            </NavLink>
          ))}
        </nav>
        {user && <button className="mt-auto flex cursor-pointer items-center gap-3 px-3 py-2 text-sm text-slate-400 hover:text-white" onClick={signOut}><LogOut size={18} />Sign out</button>}
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} />}
      <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur">
        <button className="btn-secondary lg:invisible" onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={18} /></button>
        {user ? (
          <div className="flex items-center gap-3"><Notifications /><div className="text-right text-sm leading-tight"><div className="font-semibold">{user.name}</div><div className="text-xs capitalize text-slate-500">{user.role}</div></div></div>
        ) : <Link to="/login" className="btn-primary">Sign in</Link>}
      </header>
      <main className="mx-auto max-w-6xl p-4 sm:p-6"><Outlet /></main>
    </div>
  )
}
