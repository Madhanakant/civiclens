import { ArrowRight, Camera, CopyCheck, Gauge, MapPinned, Mic, ScanEye, Wrench } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand } from '../components/Layout'
import { CATEGORIES } from '../lib/api'
import { useApi, useAuth } from '../lib/hooks'

type Stats = { total: number; resolved: number; open: number; avg_resolution_hours: number | null; includes_demo_data: boolean }

const STEPS = [
  [Camera, 'Report', 'Add a photo or description and drop a pin.'],
  [ScanEye, 'Analyse', 'The issue is categorised and scored, with its reasons shown.'],
  [Wrench, 'Resolve', 'A department is assigned and you see each status change.'],
] as const
const AI = [
  [ScanEye, 'Classification', 'Suggests a category from your words, and from photos when an image model is configured. Low confidence is flagged, and you can correct it.'],
  [Gauge, 'Explainable priority', 'Severity, hazard, age, report count and confidence, each shown with its points.'],
  [CopyCheck, 'Duplicate suggestions', 'Nearby similar reports are flagged for a person to review. Nothing merges by itself.'],
  [Mic, 'Voice input', 'Dictate a report where your browser or the server supports transcription.'],
] as const

export default function Landing() {
  const { data, error } = useApi<Stats>('/public/stats')
  const { user } = useAuth()
  const cta = user ? '/report' : '/register'
  const stats = [
    ['Reports filed', data?.total], ['Resolved', data?.resolved], ['Open now', data?.open],
    ['Average resolution', data && (data.avg_resolution_hours == null ? 'No data' : `${data.avg_resolution_hours} h`)],
  ]
  return (
    <div className="bg-white">
      <div className="bg-ink-950 text-white">
        <nav className="mx-auto flex max-w-6xl items-center justify-between p-4">
          <Brand />
          <div className="flex items-center gap-4 text-sm"><Link to="/map" className="hover:text-accent-300">Issue map</Link><Link to={user ? '/dashboard' : '/login'} className="btn bg-white text-ink-900">{user ? 'Dashboard' : 'Sign in'}</Link></div>
        </nav>
        <header className="mx-auto max-w-6xl animate-rise px-4 pb-16 pt-14">
          <p className="mb-4 flex items-center gap-2 text-sm font-semibold text-accent-300"><MapPinned size={16} /> Public issue intelligence</p>
          <h1 className="max-w-3xl text-4xl font-extrabold leading-tight sm:text-6xl">See it. Report it.<br />Follow it until it's fixed.</h1>
          <p className="mt-5 max-w-xl text-lg text-slate-300">CivicLens helps citizens report potholes, waste, leaks and dark streets, and helps authorities decide what to fix first.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to={cta} className="btn bg-accent-300 text-ink-950">Report an issue <ArrowRight size={16} /></Link>
            <Link to="/map" className="btn border border-slate-600">Explore the map</Link>
          </div>
          <dl className="mt-14 grid grid-cols-2 gap-px overflow-hidden rounded-2xl bg-ink-800 md:grid-cols-4">
            {stats.map(([label, value]) => (
              <div key={label as string} className="bg-ink-900 p-5"><dt className="text-xs uppercase text-slate-400">{label}</dt><dd className="mt-1 font-display text-3xl font-extrabold">{value ?? '–'}</dd></div>
            ))}
          </dl>
          {error && <p className="mt-2 text-sm text-red-300">Live statistics unavailable: {error}</p>}
          {data?.includes_demo_data && <p className="mt-2 text-xs text-amber-300">These figures include clearly marked demo data.</p>}
        </header>
      </div>
      <main className="mx-auto max-w-6xl space-y-16 px-4 py-16">
        <section><h2 className="mb-6 text-3xl font-extrabold">How it works</h2>
          <ol className="grid gap-4 md:grid-cols-3">{STEPS.map(([Icon, title, text], i) => (
            <li key={title} className="card"><Icon className="text-accent-700" /><h3 className="mt-3 font-bold">{i + 1}. {title}</h3><p className="mt-1 text-sm text-slate-600">{text}</p></li>
          ))}</ol>
        </section>
        <section><h2 className="mb-6 text-3xl font-extrabold">What the AI does, and what it doesn't</h2>
          <div className="grid gap-4 sm:grid-cols-2">{AI.map(([Icon, title, text]) => (
            <div key={title} className="card flex gap-4"><Icon className="shrink-0 text-accent-700" /><div><h3 className="font-bold">{title}</h3><p className="mt-1 text-sm text-slate-600">{text}</p></div></div>
          ))}</div>
        </section>
        <section><h2 className="mb-6 text-3xl font-extrabold">Issue categories</h2>
          <ul className="flex flex-wrap gap-3">{Object.values(CATEGORIES).map((c) => (
            <li key={c.label} className="flex items-center gap-2 rounded-full border border-slate-200 py-2 pl-2 pr-4 text-sm font-semibold"><span className="pin size-7" style={{ background: c.color }}>{c.code}</span>{c.label}</li>
          ))}</ul>
        </section>
        <section className="grid gap-4 md:grid-cols-2">
          {[['For citizens', ['A timeline for every report', 'Notifications when the status changes', 'Rate the fix once it is resolved', 'Your name and photos stay off the public map']],
            ['For authorities', ['A queue sorted by explainable priority', 'Duplicate reports linked after review', 'Department assignment and proof photos', 'Response times, trends and hotspots']]].map(([title, items]) => (
            <div key={title as string} className="card"><h3 className="text-xl font-bold">{title}</h3><ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-600">{(items as string[]).map((i) => <li key={i}>{i}</li>)}</ul></div>
          ))}
        </section>
        <section className="rounded-3xl bg-ink-900 p-10 text-center text-white">
          <h2 className="text-3xl font-extrabold">Seen something broken?</h2>
          <Link to={cta} className="btn mt-5 bg-accent-300 text-ink-950">Report it now <ArrowRight size={16} /></Link>
        </section>
      </main>
    </div>
  )
}
