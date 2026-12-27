import { Star } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import MapView from '../components/MapView'
import { Alert, AuthImage, CategoryBadge, DemoTag, Loading, PageHeader, PriorityBadge, Select, StatusBadge } from '../components/ui'
import { CATEGORIES, api, pretty, when, type Department, type Detail } from '../lib/api'
import { useAction, useApi, useAuth } from '../lib/hooks'
import { shrinkAll } from '../lib/images'

type Act = (path: string, body: unknown, method?: string) => Promise<boolean>
type Officer = { id: number; name: string; department_id: number }

function Manage({ r, act, busy }: { r: Detail; act: Act; busy: boolean }) {
  const departments = useApi<Department[]>('/departments')
  const officers = useApi<Officer[]>('/officers')
  const [dept, setDept] = useState(String(r.department_id ?? ''))
  const [officer, setOfficer] = useState(String(r.officer_id ?? ''))
  const [status, setStatus] = useState('')
  const [note, setNote] = useState('')
  const [linked, setLinked] = useState(false)
  const [files, setFiles] = useState<File[]>([])
  if (!r.can_manage) return <Alert tone="info">This report belongs to another department, so you can view it but not change it.</Alert>
  const open = !['resolved', 'rejected'].includes(r.status)
  return (
    <section className="card space-y-4">
      <h2 className="font-bold">Manage</h2>
      {open && (
        <div className="flex flex-wrap items-end gap-3">
          <Select label="Department" value={dept} onChange={(v) => { setDept(v); setOfficer('') }} all="Choose…" options={(departments.data ?? []).filter((d) => d.is_active).map((d) => [String(d.id), d.name])} />
          <Select label="Officer" value={officer} onChange={setOfficer} all="Unassigned" options={(officers.data ?? []).filter((o) => String(o.department_id) === dept).map((o) => [String(o.id), o.name])} />
          <button className="btn-secondary" disabled={!dept || busy} onClick={() => act('assign', { department_id: Number(dept), officer_id: officer ? Number(officer) : null })}>Assign</button>
        </div>
      )}
      <div className="space-y-3">
        <Select label="New status" value={status} onChange={setStatus} all="Choose…" options={r.allowed_statuses} />
        <label className="block"><span className="label">Note {['resolved', 'rejected'].includes(status) && '(required)'}</span><textarea className="input" maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} /></label>
        {r.cluster_id && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={linked} onChange={(e) => setLinked(e.target.checked)} />Also update linked reports where allowed</label>}
        <button className="btn-primary" disabled={!status || busy} onClick={async () => { if (await act('status', { status, note, apply_to_linked: linked })) { setStatus(''); setNote('') } }}>Update status</button>
      </div>
      <div className="flex flex-wrap items-end gap-3 border-t border-slate-100 pt-4">
        <label className="block"><span className="label">Proof photos</span><input className="input" type="file" multiple accept="image/jpeg,image/png,image/webp" onChange={async (e) => setFiles(await shrinkAll(Array.from(e.target.files ?? []).slice(0, 4)))} /></label>
        <button className="btn-secondary" disabled={!files.length || busy} onClick={() => { const body = new FormData(); files.forEach((f) => body.append('images', f)); act('proof', body) }}>Upload proof</button>
      </div>
    </section>
  )
}

function Feedback({ r, act, busy }: { r: Detail; act: Act; busy: boolean }) {
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  if (r.feedback) return <section className="card text-sm"><h2 className="font-bold">Feedback</h2><p className="mt-1">{r.feedback.rating}/5 {r.feedback.comment}</p></section>
  if (!r.is_owner || r.status !== 'resolved') return null
  return (
    <section className="card space-y-3">
      <h2 className="font-bold">How was the fix?</h2>
      <div className="flex gap-1">{[1, 2, 3, 4, 5].map((n) => (
        <button key={n} aria-label={`${n} star${n > 1 ? 's' : ''}`} aria-pressed={rating === n} className="cursor-pointer" onClick={() => setRating(n)}><Star className={n <= rating ? 'fill-amber-400 text-amber-400' : 'text-slate-300'} /></button>
      ))}</div>
      <textarea className="input" aria-label="Comment" maxLength={1000} value={comment} onChange={(e) => setComment(e.target.value)} />
      <button className="btn-primary" disabled={!rating || busy} onClick={() => act('feedback', { rating, comment })}>Send feedback</button>
    </section>
  )
}

export default function ReportDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const { data: r, error, reload } = useApi<Detail>(`/reports/${id}`)
  const action = useAction()
  if (!r || String(r.id) !== id) return <Loading error={error} />
  const a = r.analysis
  const staff = user!.role !== 'citizen'
  const act: Act = (path, body, method = 'POST') => action.run(async () => { await api(`/reports/${r.id}/${path}`, method, body); reload() })
  const canCorrect = staff ? r.can_manage : r.status === 'reported'
  const pending = r.duplicates?.filter((d) => d.state === 'pending') ?? []

  return (
    <>
      <PageHeader title={`#${r.id} ${r.title}`} sub={`${when(r.created_at)}${r.address ? ` · ${r.address}` : ''}`}>
        <div className="flex flex-wrap items-center gap-2">{r.is_demo && <DemoTag />}<CategoryBadge category={r.category} /><PriorityBadge level={r.priority_level} /><StatusBadge status={r.status} /></div>
      </PageHeader>
      <div className="mb-4"><Alert>{action.error}</Alert></div>
      <div className="grid items-start gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <section className="card space-y-3">
            <p className="whitespace-pre-wrap text-sm">{r.description || 'No description given.'}</p>
            {r.images.length > 0 && <div className="grid gap-3 sm:grid-cols-2">{r.images.map((k) => <AuthImage key={k} reportId={r.id} id={k} alt="Reported issue" />)}</div>}
            {staff && <p className="text-xs text-slate-500">Reported by {r.reporter_name}{r.reporter_email && ` (${r.reporter_email})`}</p>}
          </section>
          {a && (
            <section className="card space-y-3 text-sm">
              <div className="flex flex-wrap items-center gap-2"><h2 className="font-bold">AI analysis</h2>{a.is_demo && <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-bold text-amber-800">Demo mode: rule-based, no AI model</span>}</div>
              <p>{a.explanation}</p>
              <p>Suggested <b>{pretty(a.predicted_category)}</b> at {Math.round(a.confidence * 100)}% confidence.{a.is_uncertain && <span className="ml-1 font-semibold text-amber-700">Uncertain, please check.</span>}</p>
              {a.details.warnings.map((w) => <p key={w} className="text-amber-700">{w}</p>)}
              {(a.details.duration || a.details.landmark) && <p className="text-slate-600">{a.details.duration && `Duration: ${a.details.duration}. `}{a.details.landmark && `Landmark: ${a.details.landmark}.`}</p>}
              <div><b>Severity {r.severity}/100</b><ul className="mt-1 text-slate-600">{a.severity_reasons.map((s) => <li key={s.reason}>{s.points > 0 ? '+' : ''}{s.points} {s.reason}</li>)}</ul>
                {r.category !== a.predicted_category && <p className="text-xs text-slate-500">These reasons are for the original suggestion. The current severity uses the corrected category.</p>}</div>
              <p className="text-xs text-slate-500">Image: {a.providers.image}. Text: {a.providers.text}.</p>
              {canCorrect && <div className="w-56"><Select label="Correct the category" value={r.category} onChange={(category) => act('category', { category }, 'PATCH')} options={Object.keys(CATEGORIES)} /></div>}
            </section>
          )}
          {staff && <Manage key={`${r.id}-${r.department_id}`} r={r} act={act} busy={action.busy} />}
          {staff && (pending.length > 0 || !!r.linked?.length) && (
            <section className="card space-y-3 text-sm">
              <h2 className="font-bold">Duplicate review</h2>
              {pending.map((d) => (
                <div key={d.id} className="rounded-xl border border-amber-200 bg-amber-50 p-3">
                  <Link className="font-semibold text-accent-700" to={`/reports/${d.other.id}`}>#{d.other.id} {d.other.title}</Link>
                  <p>Match {Math.round(d.score * 100)}%: {d.components.distance_m} m apart, text {Math.round(d.components.text * 100)}%{d.components.image != null && `, image ${Math.round(d.components.image * 100)}%`}</p>
                  <div className="mt-2 flex gap-2">
                    {[true, false].map((confirm) => <button key={String(confirm)} className={confirm ? 'btn-primary' : 'btn-secondary'} disabled={action.busy}
                      onClick={() => action.run(async () => { await api(`/duplicates/${d.id}/review`, 'POST', { confirm }); reload() })}>{confirm ? 'Same issue: link' : 'Different issue'}</button>)}
                  </div>
                </div>
              ))}
              {r.linked?.map((x) => <p key={x.id}>Linked: <Link className="font-semibold text-accent-700" to={`/reports/${x.id}`}>#{x.id} {x.title}</Link> ({pretty(x.status)})</p>)}
            </section>
          )}
        </div>
        <div className="space-y-5">
          <MapView className="h-56" picked={{ lat: r.latitude, lng: r.longitude }} />
          <section className="card text-sm">
            <h2 className="font-bold">Priority {r.priority_score}/100</h2>
            <ul className="mt-2 space-y-2">{r.priority_breakdown.map((b) => (
              <li key={b.factor}><div className="flex justify-between capitalize"><span>{b.factor}</span><span>{b.max ? `${b.points}/${b.max}` : ''}</span></div>
                {b.max > 0 && <div className="h-1.5 rounded bg-slate-100"><div className="h-full rounded bg-accent-500" style={{ width: `${(b.points / b.max) * 100}%` }} /></div>}
                <div className="text-xs text-slate-500">{b.detail}</div></li>
            ))}</ul>
          </section>
          <section className="card text-sm">
            <h2 className="font-bold">Timeline</h2>
            <p className="text-xs text-slate-500">{r.department ? `Department: ${r.department}` : 'Not yet assigned'}{r.officer_name && ` · ${r.officer_name}`}{r.linked_count > 1 && ` · ${r.linked_count} citizens reported this`}</p>
            <ol className="mt-3 space-y-3 border-l-2 border-slate-200 pl-4">{r.history.map((h, i) => (
              <li key={i}><b>{pretty(h.to_status)}</b><div className="text-xs text-slate-500">{when(h.created_at)}{h.changed_by && ` · ${h.changed_by}`}</div>{h.note && <p>{h.note}</p>}</li>
            ))}</ol>
          </section>
          {(r.resolution_note && r.status === 'resolved' || r.proof_images.length > 0) && (
            <section className="card space-y-2 text-sm"><h2 className="font-bold">Resolution</h2>{r.status === 'resolved' && <p>{r.resolution_note}</p>}
              {r.proof_images.map((k) => <AuthImage key={k} reportId={r.id} id={k} alt="Proof of work" />)}</section>
          )}
          <Feedback r={r} act={act} busy={action.busy} />
        </div>
      </div>
    </>
  )
}
