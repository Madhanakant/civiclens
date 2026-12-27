import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Loading, PageHeader, Pager, ReportRow, Select, Stat } from '../components/ui'
import { STATUSES, type Paged, type Summary } from '../lib/api'
import { useApi } from '../lib/hooks'

export default function Dashboard() {
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const list = useApi<Paged<Summary>>(`/reports?mine=true&page=${page}&page_size=10${status && `&status=${status}`}`)
  const all = useApi<Paged<Summary>>('/reports?mine=true&page_size=1')
  const done = useApi<Paged<Summary>>('/reports?mine=true&page_size=1&status=resolved')
  const rejected = useApi<Paged<Summary>>('/reports?mine=true&page_size=1&status=rejected')
  const open = all.data && done.data && rejected.data ? all.data.total - done.data.total - rejected.data.total : '–'
  return (
    <>
      <PageHeader title="My reports" sub="Track what you have filed."><Link to="/report" className="btn-primary">Submit a report</Link></PageHeader>
      <div className="mb-5 grid gap-4 sm:grid-cols-3">
        <Stat label="Submitted" value={all.data?.total ?? '–'} />
        <Stat label="Open" value={open} />
        <Stat label="Resolved" value={done.data?.total ?? '–'} />
      </div>
      <div className="mb-4 w-48"><Select label="Status" value={status} onChange={(v) => { setStatus(v); setPage(1) }} options={STATUSES} all="All statuses" /></div>
      {!list.data ? <Loading error={list.error} /> : (
        <>
          <div className="space-y-3">{list.data.items.map((r) => <ReportRow key={r.id} r={r} />)}</div>
          {!list.data.total && <div className="card text-center text-sm text-slate-500">No reports here yet.</div>}
          <Pager page={page} size={10} total={list.data.total} onChange={setPage} />
        </>
      )}
    </>
  )
}
