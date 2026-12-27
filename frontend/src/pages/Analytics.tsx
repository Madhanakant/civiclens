import { useState, type ReactElement } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Loading, PageHeader, Select, Stat } from '../components/ui'
import { CATEGORIES, pretty } from '../lib/api'
import { useApi } from '../lib/hooks'

type Data = {
  total: number; resolved: number; pending: number; rejected: number; demo_count: number
  avg_resolution_hours: number | null; avg_response_hours: number | null
  categories: { category: string; count: number }[]; trend: { date: string; created: number; resolved: number }[]
  departments: { name: string; total: number; resolved: number; avg_resolution_hours: number | null }[]
  hotspots: { latitude: number; longitude: number; count: number; top_category: string }[]
}

const Chart = ({ title, children }: { title: string; children: ReactElement }) => (
  <section className="card"><h2 className="mb-3 font-bold">{title}</h2><div className="h-64"><ResponsiveContainer>{children}</ResponsiveContainer></div></section>
)

export default function Analytics() {
  const [days, setDays] = useState('30')
  const { data: d, error } = useApi<Data>(`/analytics?days=${days}`)
  if (!d) return <Loading error={error} />
  const hrs = (v: number | null) => (v == null ? '–' : `${v} h`)
  return (
    <>
      <PageHeader title="Analytics" sub="Figures cover reports created in the selected period.">
        <Select label="Period" value={days} onChange={setDays} options={[['7', '7 days'], ['30', '30 days'], ['90', '90 days'], ['365', '1 year']]} />
      </PageHeader>
      {d.demo_count > 0 && <p className="mb-3 text-sm text-amber-700">Includes {d.demo_count} demo report(s).</p>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Stat label="Total" value={d.total} hint={`${d.rejected} rejected`} />
        <Stat label="Resolved" value={d.resolved} />
        <Stat label="Pending" value={d.pending} />
        <Stat label="Avg resolution" value={hrs(d.avg_resolution_hours)} />
        <Stat label="Avg first response" value={hrs(d.avg_response_hours)} />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Chart title="Created and resolved per day">
          <LineChart data={d.trend}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} fontSize={11} /><YAxis allowDecimals={false} fontSize={11} width={28} /><Tooltip /><Legend />
            <Line dataKey="created" name="Created" stroke="#0369a1" strokeWidth={2} dot={false} /><Line dataKey="resolved" name="Resolved" stroke="#14b8a6" strokeWidth={2} strokeDasharray="5 3" dot={false} /></LineChart>
        </Chart>
        <Chart title="Issues by category">
          <BarChart data={d.categories.map((c) => ({ ...c, name: pretty(c.category) }))} layout="vertical"><XAxis type="number" allowDecimals={false} fontSize={11} /><YAxis type="category" dataKey="name" width={100} fontSize={11} /><Tooltip />
            <Bar dataKey="count" name="Reports" radius={4}>{d.categories.map((c) => <Cell key={c.category} fill={CATEGORIES[c.category].color} />)}</Bar></BarChart>
        </Chart>
        <Chart title="Department workload">
          <BarChart data={d.departments}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="name" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} width={28} /><Tooltip /><Legend />
            <Bar dataKey="total" name="Total" fill="#132844" radius={4} /><Bar dataKey="resolved" name="Resolved" fill="#14b8a6" radius={4} /></BarChart>
        </Chart>
        <section className="card overflow-x-auto"><h2 className="mb-2 font-bold">Department performance</h2>
          <table className="table"><thead><tr><th>Department</th><th>Total</th><th>Resolved</th><th>Avg time</th></tr></thead>
            <tbody>{d.departments.map((x) => <tr key={x.name}><td>{x.name}</td><td>{x.total}</td><td>{x.resolved}</td><td>{hrs(x.avg_resolution_hours)}</td></tr>)}</tbody></table>
        </section>
      </div>
      <section className="card mt-4"><h2 className="font-bold">Geographic hotspots</h2>
        <p className="text-xs text-slate-500">Grid cells of about 500 m with two or more reports.</p>
        {!d.hotspots.length && <p className="mt-2 text-sm text-slate-500">No hotspots in this period.</p>}
        <ul className="mt-2 text-sm">{d.hotspots.map((h) => (
          <li key={`${h.latitude},${h.longitude}`} className="border-t border-slate-100 py-2"><a className="text-accent-700 underline" target="_blank" rel="noreferrer" href={`https://www.openstreetmap.org/#map=17/${h.latitude}/${h.longitude}`}>{h.latitude}, {h.longitude}</a>: {h.count} reports, mostly {pretty(h.top_category).toLowerCase()}</li>
        ))}</ul>
      </section>
    </>
  )
}
