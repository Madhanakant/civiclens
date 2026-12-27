import { useCallback, useState } from 'react'
import MapView, { type Point } from '../components/MapView'
import { Alert, PageHeader, Select } from '../components/ui'
import { CATEGORIES, PRIORITIES, STATUSES, pretty, type Paged, type Summary } from '../lib/api'
import { useApi, useAuth } from '../lib/hooks'

export default function MapPage() {
  const { user } = useAuth()
  const [f, setF] = useState({ category: '', status: '', since: '', until: '' })
  const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString()
  const { data, error } = useApi<Point[]>(`/public/map?${query}`)
  const mine = useApi<Paged<Summary>>(user?.role === 'citizen' ? '/reports?mine=true&page_size=100' : null)
  // Only offer a link where the signed-in person is allowed to open the report.
  const canOpen = useCallback((id: number) => !!user && (user.role !== 'citizen' || !!mine.data?.items.some((r) => r.id === id)), [user, mine.data])
  const date = (key: 'since' | 'until', label: string) => (
    <label><span className="label">{label}</span><input type="date" className="input" value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })} /></label>
  )
  return (
    <>
      <PageHeader title="Issue map" sub="Locations are approximate. Reporter details and photos are not shown." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select label="Category" value={f.category} onChange={(category) => setF({ ...f, category })} all="All" options={Object.keys(CATEGORIES)} />
        <Select label="Status" value={f.status} onChange={(status) => setF({ ...f, status })} all="All except rejected" options={STATUSES} />
        {date('since', 'From')}{date('until', 'To')}
        <span className="pb-2.5 text-sm text-slate-500">{data?.length ?? 0} shown</span>
      </div>
      <Alert>{error}</Alert>
      <MapView points={data} canOpen={canOpen} className="h-[62vh]" />
      <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-600">
        {Object.values(CATEGORIES).map((c) => <span key={c.code} className="flex items-center gap-1.5"><span className="pin size-5 text-[10px]" style={{ background: c.color }}>{c.code}</span>{c.label}</span>)}
        <span className="ml-auto flex gap-3">Ring: {Object.entries(PRIORITIES).map(([k, v]) => <span key={k} className="flex items-center gap-1"><span className="size-3 rounded-full border-2" style={{ borderColor: v }} />{pretty(k)}</span>)}</span>
      </div>
    </>
  )
}
