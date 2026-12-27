import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CategoryBadge, DemoTag, Loading, PageHeader, Pager, PriorityBadge, Select, StatusBadge } from '../components/ui'
import { CATEGORIES, PRIORITIES, STATUSES, pretty, when, type Department, type Paged, type Summary } from '../lib/api'
import { useApi, useAuth } from '../lib/hooks'

type Pending = { id: number; score: number; report: Summary; candidate: Summary }

export default function Authority() {
  const { user } = useAuth()
  const [f, setF] = useState({ q: '', status: '', category: '', priority: '', department_id: user?.role === 'officer' ? String(user.department_id ?? '') : '', sort: 'priority' })
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const set = (k: keyof typeof f) => (v: string) => { setF((old) => ({ ...old, [k]: v })); setPage(1) }
  useEffect(() => { const t = setTimeout(() => set('q')(search), 300); return () => clearTimeout(t) }, [search])
  const query = new URLSearchParams({ ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), page: String(page), page_size: '15' })
  const { data, error } = useApi<Paged<Summary>>(`/reports?${query}`)
  const departments = useApi<Department[]>('/departments')
  const dupes = useApi<Pending[]>('/duplicates')

  return (
    <>
      <PageHeader title="Authority desk" sub="Verify, assign and resolve reports." />
      {!!dupes.data?.length && (
        <details className="card mb-4 text-sm"><summary className="cursor-pointer font-bold">{dupes.data.length} possible duplicate(s) waiting for review</summary>
          <ul className="mt-3 space-y-2">{dupes.data.map((d) => <li key={d.id}><Link className="text-accent-700 underline" to={`/reports/${d.report.id}`}>#{d.report.id} {d.report.title}</Link> and #{d.candidate.id} {d.candidate.title} ({Math.round(d.score * 100)}% match)</li>)}</ul>
        </details>
      )}
      <div className="card mb-4 flex flex-wrap items-end gap-3">
        <label className="min-w-48 flex-1"><span className="label">Search</span><input className="input" placeholder="Title, address or #id" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
        <Select label="Status" value={f.status} onChange={set('status')} all="All" options={STATUSES} />
        <Select label="Category" value={f.category} onChange={set('category')} all="All" options={Object.keys(CATEGORIES)} />
        <Select label="Priority" value={f.priority} onChange={set('priority')} all="All" options={Object.keys(PRIORITIES)} />
        <Select label="Department" value={f.department_id} onChange={set('department_id')} all="All" options={(departments.data ?? []).map((d) => [String(d.id), d.name])} />
        <Select label="Sort" value={f.sort} onChange={set('sort')} options={['priority', 'newest', 'oldest']} />
      </div>
      {!data ? <Loading error={error} /> : (
        <>
          <div className="card overflow-x-auto p-0">
            <table className="table">
              <thead><tr><th>Report</th><th>Category</th><th>Priority</th><th>Status</th><th>Department</th><th>Created</th></tr></thead>
              <tbody>{data.items.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td><Link to={`/reports/${r.id}`} className="font-semibold text-ink-900 hover:text-accent-700">#{r.id} {r.title}</Link> {r.is_demo && <DemoTag />}</td>
                  <td><CategoryBadge category={r.category} /></td><td><PriorityBadge level={r.priority_level} /></td><td><StatusBadge status={r.status} /></td>
                  <td>{r.department ?? <span className="text-slate-400">{pretty('unassigned')}</span>}</td><td className="whitespace-nowrap">{when(r.created_at)}</td>
                </tr>
              ))}</tbody>
            </table>
            {!data.total && <p className="p-6 text-center text-sm text-slate-500">No reports match these filters.</p>}
          </div>
          <Pager page={page} size={15} total={data.total} onChange={setPage} />
        </>
      )}
    </>
  )
}
