export type Role = 'citizen' | 'officer' | 'admin'
export type User = { id: number; email: string; name: string; phone: string; role: Role; department_id: number | null; is_active: boolean; is_demo: boolean }
export type Summary = {
  id: number; title: string; category: string; status: string; severity: number; priority_level: string; priority_score: number
  latitude: number; longitude: number; address: string; department: string | null; cluster_id: number | null; created_at: string; is_demo: boolean
}
export type Analysis = {
  predicted_category: string; confidence: number; is_uncertain: boolean; is_demo: boolean; explanation: string; severity: number
  severity_reasons: { reason: string; points: number }[]
  details: { duration: string | null; landmark: string | null; warnings: string[] }
  providers: { image: string; text: string }
}
export type Detail = Summary & {
  description: string; category_source: string; department_id: number | null; resolution_note: string; linked_count: number
  priority_breakdown: { factor: string; points: number; max: number; detail: string }[]
  images: string[]; proof_images: string[]; analysis: Analysis | null
  history: { to_status: string; note: string; created_at: string; changed_by: string | null }[]
  feedback: { rating: number; comment: string } | null
  is_owner: boolean; can_manage: boolean; allowed_statuses: string[]
  reporter_name?: string; reporter_email?: string; officer_id?: number | null; officer_name?: string | null
  duplicates?: Suggestion[]; linked?: Summary[]
}
export type Suggestion = { id: number; score: number; state: string; components: { distance_m: number; text: number; image: number | null }; other: Summary }
export type Paged<T> = { items: T[]; total: number; page: number; page_size: number }
export type Department = { id: number; name: string; description: string; is_active: boolean }

export const CATEGORIES: Record<string, { label: string; color: string; code: string }> = {
  pothole: { label: 'Pothole', color: '#c2410c', code: 'P' },
  road_damage: { label: 'Road damage', color: '#92400e', code: 'R' },
  garbage: { label: 'Garbage', color: '#4d7c0f', code: 'G' },
  water_leakage: { label: 'Water leakage', color: '#0369a1', code: 'W' },
  drainage: { label: 'Drainage', color: '#0f766e', code: 'D' },
  streetlight: { label: 'Streetlight', color: '#a16207', code: 'L' },
  other: { label: 'Other', color: '#475569', code: 'O' },
}
export const STATUSES = ['reported', 'verified', 'assigned', 'in_progress', 'resolved', 'rejected']
export const PRIORITIES: Record<string, string> = { critical: '#dc2626', high: '#ea580c', medium: '#ca8a04', low: '#64748b' }
export const pretty = (s: string) => CATEGORIES[s]?.label ?? s.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
export const when = (s: string) => new Date(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

const KEY = 'civiclens.token'
export const token = {
  get: () => localStorage.getItem(KEY),
  set: (value: string | null) => (value ? localStorage.setItem(KEY, value) : localStorage.removeItem(KEY)),
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

async function request(path: string, method = 'GET', body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {}
  const current = token.get()
  if (current) headers.Authorization = `Bearer ${current}`
  const form = body instanceof FormData
  if (body !== undefined && !form) headers['Content-Type'] = 'application/json'
  let res: Response
  try {
    res = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : form ? body : JSON.stringify(body) })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.')
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    if (res.status === 401 && current) window.dispatchEvent(new Event('civiclens:signed-out'))
    throw new ApiError(res.status, data?.error?.message ?? `Request failed (${res.status})`)
  }
  return res
}

export async function api<T = unknown>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const res = await request(path, method, body)
  return (res.status === 204 ? undefined : await res.json()) as T
}

export const imageBlob = async (reportId: number, key: string) => (await request(`/reports/${reportId}/images/${key}`)).blob()
