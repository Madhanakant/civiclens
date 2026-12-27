import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { CATEGORIES, PRIORITIES, imageBlob, pretty, when, type Summary } from '../lib/api'

export const Alert = ({ children, tone = 'error' }: { children: ReactNode; tone?: 'error' | 'info' | 'warn' }) =>
  children ? (
    <div role={tone === 'error' ? 'alert' : 'status'} className={`rounded-xl border px-4 py-3 text-sm ${
      { error: 'border-red-200 bg-red-50 text-red-800', info: 'border-teal-200 bg-teal-50 text-teal-900', warn: 'border-amber-200 bg-amber-50 text-amber-900' }[tone]}`}>
      {children}
    </div>
  ) : null

export const Loading = ({ error }: { error?: string }) =>
  error ? <Alert>{error}</Alert> : <div className="animate-pulse rounded-2xl bg-slate-200/70 p-10 text-center text-sm text-slate-500">Loading…</div>

export const Badge = ({ children, color }: { children: ReactNode; color: string }) => (
  <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
    <span className="size-2 rounded-full" style={{ background: color }} />{children}
  </span>
)
export const PriorityBadge = ({ level }: { level: string }) => <Badge color={PRIORITIES[level]}>{pretty(level)}</Badge>
export const CategoryBadge = ({ category }: { category: string }) => <Badge color={CATEGORIES[category].color}>{pretty(category)}</Badge>
const STATUS_COLORS: Record<string, string> = { reported: '#64748b', verified: '#6366f1', assigned: '#0891b2', in_progress: '#d97706', resolved: '#16a34a', rejected: '#be123c' }
export const StatusBadge = ({ status }: { status: string }) => <Badge color={STATUS_COLORS[status]}>{pretty(status)}</Badge>
export const DemoTag = () => <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-amber-800">Demo data</span>

export const PageHeader = ({ title, sub, children }: { title: string; sub?: string; children?: ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
    <div><h1 className="text-2xl font-extrabold text-ink-900">{title}</h1>{sub && <p className="mt-1 text-sm text-slate-500">{sub}</p>}</div>
    {children}
  </div>
)

export const Stat = ({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) => (
  <div className="card animate-rise">
    <div className="label">{label}</div>
    <div className="font-display text-3xl font-extrabold text-ink-900">{value}</div>
    {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
  </div>
)

export const Select = ({ label, value, onChange, options, all }: { label: string; value: string; onChange: (v: string) => void; options: (string | [string, string])[]; all?: string }) => (
  <label className="block min-w-36">
    <span className="label">{label}</span>
    <select className="input" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      {all && <option value="">{all}</option>}
      {options.map((o) => { const [v, text] = Array.isArray(o) ? o : [o, pretty(o)]; return <option key={v} value={v}>{text}</option> })}
    </select>
  </label>
)

export function Pager({ page, size, total, onChange }: { page: number; size: number; total: number; onChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size))
  return (
    <div className="mt-4 flex items-center justify-between text-sm text-slate-500">
      <span>{total} result{total === 1 ? '' : 's'}</span>
      <div className="flex items-center gap-2">
        <button className="btn-secondary" disabled={page <= 1} onClick={() => onChange(page - 1)}>Previous</button>
        <span>{page} / {pages}</span>
        <button className="btn-secondary" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</button>
      </div>
    </div>
  )
}

export const ReportRow = ({ r }: { r: Summary }) => (
  <Link to={`/reports/${r.id}`} className="card flex flex-wrap items-center justify-between gap-3 transition hover:-translate-y-0.5 hover:shadow-md">
    <div className="min-w-0">
      <div className="flex items-center gap-2"><span className="truncate font-semibold text-ink-900">#{r.id} {r.title}</span>{r.is_demo && <DemoTag />}</div>
      <div className="mt-1 text-xs text-slate-500">{when(r.created_at)}{r.address && ` · ${r.address}`}</div>
    </div>
    <div className="flex flex-wrap gap-2"><CategoryBadge category={r.category} /><PriorityBadge level={r.priority_level} /><StatusBadge status={r.status} /></div>
  </Link>
)

/** Photos need the auth header, so they are fetched as blobs. */
export function AuthImage({ reportId, id, alt }: { reportId: number; id: string; alt: string }) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let live = true, made = ''
    imageBlob(reportId, id).then((b) => { if (live) setUrl((made = URL.createObjectURL(b))) }, () => live && setFailed(true))
    return () => { live = false; if (made) URL.revokeObjectURL(made) }
  }, [reportId, id])
  if (!url) return <div className="grid h-48 place-items-center rounded-xl bg-slate-100 text-xs text-slate-500">{failed ? 'Photo unavailable' : 'Loading photo…'}</div>
  return <a href={url} target="_blank" rel="noreferrer"><img src={url} alt={alt} className="h-48 w-full rounded-xl object-cover" /></a>
}
