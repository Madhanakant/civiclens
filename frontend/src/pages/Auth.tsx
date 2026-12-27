import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { Brand } from '../components/Layout'
import { Alert } from '../components/ui'
import { api, type User } from '../lib/api'
import { useAction, useAuth } from '../lib/hooks'

export default function Auth({ mode }: { mode: 'login' | 'register' }) {
  const { user, signIn } = useAuth()
  const { state } = useLocation()
  const { busy, error, run } = useAction()
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const register = mode === 'register'
  if (user) return <Navigate to={state?.from ?? (user.role === 'citizen' ? '/dashboard' : '/authority')} replace />

  const submit = (e: FormEvent) => {
    e.preventDefault()
    run(async () => {
      const res = await api<{ access_token: string; user: User }>(`/auth/${mode}`, 'POST', register ? form : { email: form.email, password: form.password })
      signIn(res.access_token, res.user)
    })
  }
  const field = (key: keyof typeof form, label: string, type: string, auto: string, min?: number) => (
    <label className="block"><span className="label">{label}</span>
      <input className="input" type={type} autoComplete={auto} minLength={min} required value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </label>
  )
  return (
    <div className="grid min-h-screen place-items-center bg-ink-950 p-4">
      <div className="w-full max-w-sm animate-rise">
        <div className="mb-6 flex justify-center"><Brand /></div>
        <form onSubmit={submit} className="card space-y-4 p-7">
          <h1 className="text-xl font-extrabold">{register ? 'Create your account' : 'Welcome back'}</h1>
          <Alert>{error}</Alert>
          {register && field('name', 'Full name', 'text', 'name', 2)}
          {field('email', 'Email', 'email', 'email')}
          {field('password', 'Password', 'password', register ? 'new-password' : 'current-password', register ? 8 : undefined)}
          {register && <p className="text-xs text-slate-500">At least 8 characters, with a letter and a number.</p>}
          <button className="btn-primary w-full" disabled={busy}>{busy ? 'Please wait…' : register ? 'Register' : 'Sign in'}</button>
          <p className="text-center text-sm text-slate-500">
            {register ? 'Already registered? ' : 'New here? '}
            <Link className="font-semibold text-accent-700" to={register ? '/login' : '/register'} state={state}>{register ? 'Sign in' : 'Create an account'}</Link>
          </p>
        </form>
      </div>
    </div>
  )
}
