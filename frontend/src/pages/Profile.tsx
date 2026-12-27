import { useState, type FormEvent } from 'react'
import { Alert, PageHeader } from '../components/ui'
import { api, type User } from '../lib/api'
import { useAction, useAuth } from '../lib/hooks'

export default function Profile() {
  const { user, setUser, signIn } = useAuth()
  const [profile, setProfile] = useState({ name: user!.name, phone: user!.phone })
  const [pw, setPw] = useState({ current_password: '', new_password: '' })
  const [done, setDone] = useState('')
  const info = useAction()
  const security = useAction()
  const saveProfile = (e: FormEvent) => {
    e.preventDefault()
    setDone('')
    info.run(async () => { setUser(await api<User>('/auth/me', 'PATCH', profile)); setDone('Profile saved.') })
  }
  const savePassword = (e: FormEvent) => {
    e.preventDefault()
    setDone('')
    security.run(async () => {
      const res = await api<{ access_token: string; user: User }>('/auth/password', 'POST', pw)
      signIn(res.access_token, res.user)
      setPw({ current_password: '', new_password: '' })
      setDone('Password changed. Other sessions were signed out.')
    })
  }
  return (
    <>
      <PageHeader title="Profile" sub={`${user!.email} · ${user!.role}`} />
      <div className="mb-4"><Alert tone="info">{done}</Alert></div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <form className="card space-y-3" onSubmit={saveProfile}>
          <h2 className="font-bold">Your details</h2><Alert>{info.error}</Alert>
          <label className="block"><span className="label">Name</span><input className="input" required minLength={2} value={profile.name} onChange={(e) => setProfile({ ...profile, name: e.target.value })} /></label>
          <label className="block"><span className="label">Phone (optional)</span><input className="input" maxLength={30} value={profile.phone} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} /></label>
          <button className="btn-primary" disabled={info.busy}>Save</button>
        </form>
        <form className="card space-y-3" onSubmit={savePassword}>
          <h2 className="font-bold">Change password</h2><Alert>{security.error}</Alert>
          <label className="block"><span className="label">Current password</span><input className="input" type="password" required autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></label>
          <label className="block"><span className="label">New password</span><input className="input" type="password" required minLength={8} autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></label>
          <button className="btn-primary" disabled={security.busy}>Change password</button>
        </form>
      </div>
    </>
  )
}
