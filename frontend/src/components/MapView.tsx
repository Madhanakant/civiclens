import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import 'leaflet.markercluster'
import 'leaflet.markercluster/dist/MarkerCluster.css'
import 'leaflet.markercluster/dist/MarkerCluster.Default.css'
import { useEffect, useRef } from 'react'
import { CATEGORIES, PRIORITIES, pretty } from '../lib/api'

export type Point = { id: number; latitude: number; longitude: number; category: string; priority_level: string; status: string; created_at: string; is_demo: boolean }
export type LatLng = { lat: number; lng: number }
const DEFAULT_CENTRE: [number, number] = [11.0168, 76.9558]

// Fill = category (with a letter, so colour is not the only cue). Ring = priority.
const icon = (category: string, priority: string) =>
  L.divIcon({
    className: '',
    iconSize: [30, 30],
    html: `<div class="pin" style="width:30px;height:30px;background:${CATEGORIES[category].color};border-color:${PRIORITIES[priority]}">${CATEGORIES[category].code}</div>`,
  })

const pickedIcon = L.divIcon({ className: '', iconSize: [22, 22], html: '<div class="pin" style="width:22px;height:22px;background:#0f766e"></div>' })

function popup(p: Point, canOpen: (id: number) => boolean) {
  const el = document.createElement('div')
  const lines = [`#${p.id} ${pretty(p.category)}${p.is_demo ? ' (demo data)' : ''}`, `Priority: ${pretty(p.priority_level)}`, `Status: ${pretty(p.status)}`, `Reported: ${p.created_at}`]
  lines.forEach((text) => el.appendChild(document.createElement('div')).append(text))
  if (canOpen(p.id)) {
    const a = el.appendChild(document.createElement('a'))
    a.href = `/reports/${p.id}`
    a.textContent = 'Open report'
  }
  return el
}

type Props = { points?: Point[]; picked?: LatLng | null; onPick?: (p: LatLng) => void; canOpen?: (id: number) => boolean; className?: string }

export default function MapView({ points, picked, onPick, canOpen = () => false, className = 'h-96' }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map>(null)
  const cluster = useRef<L.MarkerClusterGroup>(null)
  const marker = useRef<L.Marker>(null)
  const pick = useRef(onPick)
  pick.current = onPick

  useEffect(() => {
    const m = L.map(host.current!).setView(picked ? [picked.lat, picked.lng] : DEFAULT_CENTRE, 13)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(m)
    m.on('click', (e) => pick.current?.({ lat: e.latlng.lat, lng: e.latlng.lng }))
    cluster.current = L.markerClusterGroup().addTo(m) as L.MarkerClusterGroup
    map.current = m
    return () => { m.remove(); map.current = null; marker.current = null }
  }, [])

  useEffect(() => {
    if (!cluster.current || !points) return
    cluster.current.clearLayers()
    const markers = points.map((p) => L.marker([p.latitude, p.longitude], { icon: icon(p.category, p.priority_level), title: `#${p.id} ${pretty(p.category)}` }).bindPopup(() => popup(p, canOpen)))
    cluster.current.addLayers(markers)
    if (markers.length) map.current!.fitBounds(L.featureGroup(markers).getBounds().pad(0.2), { maxZoom: 15 })
  }, [points, canOpen])

  useEffect(() => {
    if (!map.current || !picked) return
    marker.current?.remove()
    marker.current = L.marker([picked.lat, picked.lng], { icon: pickedIcon, title: 'Selected location' }).addTo(map.current)
    map.current.panTo([picked.lat, picked.lng])
  }, [picked])

  return <div ref={host} className={`w-full overflow-hidden rounded-2xl border border-slate-200 ${className}`} />
}
