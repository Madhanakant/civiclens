import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, token, type User } from './api'

/** Fetch on mount and whenever the path changes. Stale responses are ignored. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!path) return
    let live = true
    setError('')
    api<T>(path).then((d) => live && setData(d), (e: Error) => live && setError(e.message))
    return () => { live = false }
  }, [path, tick])
  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { data, error, reload, setData }
}

/** Run a user action with a busy flag and a visible error. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError('')
    try { await fn(); return true } catch (e) { setError((e as Error).message); return false } finally { setBusy(false) }
  }
  return { busy, error, run, setError }
}

type Auth = { user: User | null; ready: boolean; signIn: (t: string, u: User) => void; signOut: () => Promise<void>; setUser: (u: User) => void }
const AuthContext = createContext<Auth>(null!)
export const useAuth = () => useContext(AuthContext)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(!token.get())
  const clear = useCallback(() => { token.set(null); setUser(null) }, [])

  useEffect(() => {
    if (token.get()) api<User>('/auth/me').then(setUser, () => {}).finally(() => setReady(true))
    window.addEventListener('civiclens:signed-out', clear)
    return () => window.removeEventListener('civiclens:signed-out', clear)
  }, [clear])

  const signIn = (t: string, u: User) => { token.set(t); setUser(u) }
  const signOut = async () => { await api('/auth/logout', 'POST').catch(() => {}); clear() }
  return <AuthContext.Provider value={{ user, ready, signIn, signOut, setUser }}>{children}</AuthContext.Provider>
}
