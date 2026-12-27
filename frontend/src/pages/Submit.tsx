import { LocateFixed, Mic, Square, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import MapView, { type LatLng } from '../components/MapView'
import { Alert, PageHeader, Select } from '../components/ui'
import { CATEGORIES, api, pretty, type Analysis, type Detail } from '../lib/api'
import { useAction, useApi } from '../lib/hooks'
import { shrinkAll } from '../lib/images'

type Config = { image_demo: boolean; text_demo: boolean; server_transcription: boolean }

/** Server transcription when configured, otherwise the browser's own speech recognition. */
function VoiceInput({ server, onText }: { server: boolean; onText: (t: string) => void }) {
  const [recording, setRecording] = useState(false)
  const { busy, error, run, setError } = useAction()
  const stopper = useRef<() => void>(null)
  const Speech = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition
  useEffect(() => () => stopper.current?.(), [])

  const start = async () => {
    setError('')
    if (server) {
      let stream: MediaStream
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }) } catch { return setError('Microphone access was not granted.') }
      const recorder = new MediaRecorder(stream)
      const chunks: Blob[] = []
      recorder.ondataavailable = (e) => chunks.push(e.data)
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop())
        const body = new FormData()
        body.append('audio', new Blob(chunks, { type: recorder.mimeType }), 'voice')
        run(async () => onText((await api<{ text: string }>('/ai/transcribe', 'POST', body)).text))
      }
      recorder.start()
      stopper.current = () => recorder.state !== 'inactive' && recorder.stop()
    } else {
      const rec = new Speech()
      rec.lang = navigator.language
      rec.continuous = true
      rec.onresult = (e: any) => { for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) onText(e.results[i][0].transcript.trim()) }
      rec.onerror = (e: any) => setError(`Dictation stopped: ${e.error}`)
      rec.onend = () => setRecording(false)
      rec.start()
      stopper.current = () => rec.stop()
    }
    setRecording(true)
  }
  const stop = () => { stopper.current?.(); setRecording(false) }

  if (!server && !Speech) return <p className="text-xs text-slate-500">Voice input isn't available: this browser has no speech recognition and no server model is configured.</p>
  return (
    <div className="space-y-2">
      <button type="button" className={recording ? 'btn-danger' : 'btn-secondary'} onClick={recording ? stop : start} disabled={busy}>
        {recording ? <><Square size={16} />Stop recording</> : <><Mic size={16} />{busy ? 'Transcribing…' : 'Record voice report'}</>}
      </button>
      <p className="text-xs text-slate-500">{server ? 'Transcribed by the CivicLens server.' : "Uses your browser's speech service, which may send audio to the browser vendor."} Check the text before submitting.</p>
      <Alert>{error}</Alert>
    </div>
  )
}

export default function Submit() {
  const navigate = useNavigate()
  const { data: config } = useApi<Config>('/public/config')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [address, setAddress] = useState('')
  const [category, setCategory] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [place, setPlace] = useState<LatLng | null>(null)
  const [preview, setPreview] = useState<Analysis>()
  const { busy, error, run, setError } = useAction()
  const thumbs = useMemo(() => files.map((f) => URL.createObjectURL(f)), [files])
  useEffect(() => () => thumbs.forEach(URL.revokeObjectURL), [thumbs])
  useEffect(() => setPreview(undefined), [title, description, files])

  const form = () => {
    const body = new FormData()
    body.append('title', title)
    body.append('description', description)
    files.forEach((f) => body.append('images', f))
    return body
  }
  const locate = () => {
    if (!navigator.geolocation) return setError('This browser cannot provide a location. Tap the map instead.')
    navigator.geolocation.getCurrentPosition(
      (p) => setPlace({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => setError('Location not available. Tap the map to place the pin.'), { enableHighAccuracy: true, timeout: 10000 })
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!place) return setError('Choose the location on the map first.')
    run(async () => {
      const body = form()
      body.append('latitude', String(place.lat))
      body.append('longitude', String(place.lng))
      body.append('address', address)
      if (category) body.append('category', category)
      const report = await api<Detail>('/reports', 'POST', body)
      navigate(`/reports/${report.id}`)
    })
  }

  return (
    <form onSubmit={submit}>
      <PageHeader title="Submit a report" sub="The date and time are recorded automatically." />
      {config?.image_demo && <div className="mb-4"><Alert tone="warn"><b>Demo mode:</b> no image model is configured, so photos are stored but not analysed. {config.text_demo && 'Categories come from keyword rules on your text.'}</Alert></div>}
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="card space-y-4">
          <label className="block"><span className="label">Title</span><input className="input" required minLength={4} maxLength={160} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Deep pothole near the bus stand" /></label>
          <label className="block"><span className="label">Description</span><textarea className="input min-h-28" maxLength={4000} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What is wrong, for how long, and is anyone at risk?" /></label>
          <VoiceInput server={!!config?.server_transcription} onText={(t) => setDescription((d) => `${d} ${t}`.trim())} />
          <label className="block"><span className="label">Photos (up to 4; JPEG, PNG or WebP; 8 MB each)</span>
            <input className="input" type="file" accept="image/jpeg,image/png,image/webp" multiple
              onChange={async (e) => { const input = e.target; const added = await shrinkAll(Array.from(input.files ?? [])); input.value = ''; setFiles((old) => [...old, ...added].slice(0, 4)) }} />
          </label>
          <div className="flex flex-wrap gap-2">{thumbs.map((url, i) => (
            <div key={url} className="relative"><img src={url} alt={files[i].name} className="size-20 rounded-lg object-cover" />
              <button type="button" aria-label={`Remove ${files[i].name}`} className="absolute -right-1 -top-1 rounded-full bg-ink-900 p-1 text-white" onClick={() => setFiles(files.filter((_, j) => j !== i))}><X size={12} /></button></div>
          ))}</div>
        </div>
        <div className="card space-y-4">
          <div className="flex items-center justify-between"><span className="label">Location: tap the map</span><button type="button" className="btn-secondary" onClick={locate}><LocateFixed size={16} />Use my location</button></div>
          <MapView picked={place} onPick={setPlace} className="h-72" />
          <p className="text-xs text-slate-500">{place ? `Selected ${place.lat.toFixed(5)}, ${place.lng.toFixed(5)}` : 'No location selected yet.'}</p>
          <label className="block"><span className="label">Address or landmark (optional)</span><input className="input" maxLength={300} value={address} onChange={(e) => setAddress(e.target.value)} /></label>
          <Select label="Category" value={category} onChange={setCategory} all="Let CivicLens suggest" options={Object.keys(CATEGORIES)} />
        </div>
      </div>
      {preview && (
        <div className="card mt-5 animate-rise">
          <h3 className="font-bold">Suggested: {pretty(preview.predicted_category)} · {Math.round(preview.confidence * 100)}% confidence · severity {preview.severity}/100</h3>
          <p className="mt-1 text-sm text-slate-600">{preview.explanation}</p>
          {preview.details.warnings.map((w) => <p key={w} className="mt-1 text-sm text-amber-700">{w}</p>)}
        </div>
      )}
      <div className="mt-5 space-y-3">
        <Alert>{error}</Alert>
        <div className="flex flex-wrap gap-3">
          <button type="button" className="btn-secondary" disabled={busy || (!description && !files.length)} onClick={() => run(async () => setPreview(await api<Analysis>('/ai/preview', 'POST', form())))}>Preview analysis</button>
          <button className="btn-primary" disabled={busy}>{busy ? 'Working…' : 'Submit report'}</button>
        </div>
      </div>
    </form>
  )
}
