import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert, Loading, PageHeader, Pager, Select, Stat } from '../components/ui'
import { api, pretty, when, type Department, type Paged, type User } from '../lib/api'
import { useAction, useApi } from '../lib/hooks'

function UserRow({ u, departments, onSaved }: { u: User; departments: Department[]; onSaved: () => void }) {
  const [role, setRole] = useState<string>(u.role)
  const [dept, setDept] = useState(String(u.department_id ?? ''))
  const [active, setActive] = useState(u.is_active)
  const { busy, error, run } = useAction()
  return (
    <tr>
      <td><b>{u.name}</b><div className="text-xs text-slate-500">{u.email}{u.is_demo && ' · demo'}</div><Alert>{error}</Alert></td>
      <td><select aria-label={`Role for ${u.email}`} className="input" value={role} onChange={(e) => setRole(e.target.value)}>{['citizen', 'officer', 'admin'].map((r) => <option key={r}>{r}</option>)}</select></td>
      <td><select aria-label={`Department for ${u.email}`} className="input" disabled={role !== 'officer'} value={dept} onChange={(e) => setDept(e.target.value)}><option value="">None</option>{departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></td>
      <td><input type="checkbox" aria-label={`${u.email} is active`} checked={active} onChange={(e) => setActive(e.target.checked)} /></td>
      <td><button className="btn-secondary" disabled={busy} onClick={() => run(async () => { await api(`/admin/users/${u.id}`, 'PATCH', { role, department_id: dept ? Number(dept) : null, is_active: active }); onSaved() })}>Save</button></td>
    </tr>
  )
}

function Users() {
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const users = useApi<Paged<User>>(`/admin/users?page=${page}&q=${encodeURIComponent(q)}`)
  const departments = useApi<Department[]>('/departments')
  if (!users.data) return <Loading error={users.error} />
  return (
    <div className="card overflow-x-auto">
      <input className="input mb-3" aria-label="Search users" placeholder="Search name or email" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
      <table className="table"><thead><tr><th>User</th><th>Role</th><th>Department</th><th>Active</th><th /></tr></thead>
        <tbody>{users.data.items.map((u) => <UserRow key={`${u.id}-${u.role}-${u.is_active}`} u={u} departments={departments.data ?? []} onSaved={users.reload} />)}</tbody></table>
      <Pager page={page} size={20} total={users.data.total} onChange={setPage} />
    </div>
  )
}

function Departments() {
  const list = useApi<Department[]>('/departments')
  const [edit, setEdit] = useState<Partial<Department>>({ name: '', description: '', is_active: true })
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    const body = { name: edit.name, description: edit.description, is_active: edit.is_active }
    await api(edit.id ? `/admin/departments/${edit.id}` : '/admin/departments', edit.id ? 'PUT' : 'POST', body)
    setEdit({ name: '', description: '', is_active: true })
    list.reload()
  })
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <form className="card space-y-3" onSubmit={(e) => { e.preventDefault(); save() }}>
        <h2 className="font-bold">{edit.id ? 'Edit department' : 'New department'}</h2><Alert>{error}</Alert>
        <label className="block"><span className="label">Name</span><input className="input" required minLength={2} value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>
        <label className="block"><span className="label">Description</span><input className="input" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />Active</label>
        <div className="flex gap-2"><button className="btn-primary" disabled={busy}>Save</button>{edit.id && <button type="button" className="btn-secondary" onClick={() => setEdit({ name: '', description: '', is_active: true })}>Cancel</button>}</div>
      </form>
      <div className="card">{list.data?.map((d) => (
        <div key={d.id} className="flex items-center justify-between border-b border-slate-100 py-2 text-sm"><span><b>{d.name}</b>{!d.is_active && ' (inactive)'}<div className="text-xs text-slate-500">{d.description}</div></span><button className="btn-secondary" onClick={() => setEdit(d)}>Edit</button></div>
      ))}</div>
    </div>
  )
}

type Audit = {
  status_changes: { id: number; report_id: number; from_status: string | null; to_status: string; by: string; note: string; created_at: string }[]
  actions: { id: number; actor: string; action: string; target: string; detail: object; created_at: string }[]
}

function AuditTrail() {
  const { data, error } = useApi<Audit>('/admin/audit')
  if (!data) return <Loading error={error} />
  return (
    <div className="space-y-4">
      <div className="card overflow-x-auto"><h2 className="font-bold">Status changes (latest 100)</h2><table className="table"><thead><tr><th>When</th><th>Report</th><th>Change</th><th>By</th><th>Note</th></tr></thead>
        <tbody>{data.status_changes.map((s) => <tr key={s.id}><td className="whitespace-nowrap">{when(s.created_at)}</td><td><Link className="text-accent-700 underline" to={`/reports/${s.report_id}`}>#{s.report_id}</Link></td><td>{s.from_status ? `${pretty(s.from_status)} → ` : ''}{pretty(s.to_status)}</td><td>{s.by}</td><td>{s.note}</td></tr>)}</tbody></table></div>
      <div className="card overflow-x-auto"><h2 className="font-bold">Other actions</h2><table className="table"><thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Target</th><th>Detail</th></tr></thead>
        <tbody>{data.actions.map((a) => <tr key={a.id}><td className="whitespace-nowrap">{when(a.created_at)}</td><td>{a.actor}</td><td>{a.action}</td><td>{a.target}</td><td className="max-w-xs break-words font-mono text-xs">{JSON.stringify(a.detail)}</td></tr>)}</tbody></table></div>
    </div>
  )
}

type Accuracy = { reviewed: number; accuracy: number | null; uncertain_rate: number | null; per_category: { category: string; precision: number | null; recall: number | null; support: number }[] }

function AiAccuracy() {
  const { data, error } = useApi<Accuracy>('/admin/ai-accuracy')
  if (!data) return <Loading error={error} />
  const pct = (v: number | null) => (v == null ? '–' : `${Math.round(Number(v) * 100)}%`)
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Reviewed reports" value={data.reviewed} hint="Demo data excluded" />
        <Stat label="Agreement with humans" value={pct(data.accuracy)} hint="An unchanged category counts as agreement" />
        <Stat label="Flagged uncertain" value={pct(data.uncertain_rate)} hint="All analyses" />
      </div>
      <div className="card overflow-x-auto"><table className="table"><thead><tr><th>Category</th><th>Precision</th><th>Recall</th><th>Support</th></tr></thead>
        <tbody>{data.per_category.map((c) => <tr key={c.category}><td>{pretty(c.category)}</td><td>{pct(c.precision)}</td><td>{pct(c.recall)}</td><td>{c.support}</td></tr>)}</tbody></table></div>
    </div>
  )
}

const TABS = { Users, Departments, 'AI accuracy': AiAccuracy, 'Audit trail': AuditTrail }

export default function Admin() {
  const [tab, setTab] = useState<keyof typeof TABS>('Users')
  const Panel = TABS[tab]
  return (
    <>
      <PageHeader title="Admin panel" sub="Review reports on the Authority desk; platform figures are under Analytics." />
      <div role="tablist" className="mb-4 flex flex-wrap gap-2">{(Object.keys(TABS) as (keyof typeof TABS)[]).map((t) => (
        <button key={t} role="tab" aria-selected={t === tab} className={t === tab ? 'btn-primary' : 'btn-secondary'} onClick={() => setTab(t)}>{t}</button>
      ))}</div>
      <Panel />
    </>
  )
}
