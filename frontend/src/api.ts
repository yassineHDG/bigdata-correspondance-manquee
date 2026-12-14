export type Level = 'high' | 'medium' | 'low'

export interface Flight {
  airline: string | null
  number: string | null
  origin: string | null
  dest: string | null
  scheduled_departure: string | null
  scheduled_arrival: string | null
}

export interface Connection {
  connection_id: string
  hub: string
  decision_time: string
  score: number
  level: Level
  alert: boolean
  layover_margin_min: number | null
  in_flight: Flight | null
  out_flight: Flight | null
}

export interface Page {
  as_of: string
  total: number
  items: Connection[]
  next_cursor: string | null
}

export interface Meta {
  run_id: string
  threshold: number
  medium_min: number
  hubs: string[]
  decision_time_min: string | null
  decision_time_max: string | null
  consistent: boolean
}

async function getJson<T>(path: string, params: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<T> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== '') query.set(key, String(value))
  const response = await fetch(`${path}${query.size ? `?${query}` : ''}`, { signal })
  if (!response.ok) throw new Error(`API ${response.status}`)
  return response.json() as Promise<T>
}

export const getMeta = (signal?: AbortSignal) => getJson<Meta>('/api/v1/meta', {}, signal)

export const getConnections = (
  params: { level: Level; hub?: string; cursor?: string | null; limit: number; asOf?: string },
  signal?: AbortSignal,
) => getJson<Page>('/api/v1/connections', { level: params.level, hub: params.hub, limit: params.limit, cursor: params.cursor ?? undefined, as_of: params.asOf }, signal)

export type FeatureValue = number | string | null

export interface ConnectionDetail extends Connection {
  in_origin: string | null
  out_dest: string | null
  in_carrier: string | null
  out_carrier: string | null
  features: Record<string, FeatureValue>
}

export interface Alternative {
  flight_id: string
  airline: string | null
  number: string | null
  origin: string | null
  dest: string | null
  scheduled_departure: string | null
  scheduled_arrival: string | null
}

export interface AlternativesPage {
  connection_id: string
  availability_verified: false
  source_available: boolean
  total: number
  items: Alternative[]
  next_offset: number | null
}

export interface Importance {
  label: string
  source: string
  families: { key: string; label: string; share: number }[]
}

export const getDetail = (id: string, signal?: AbortSignal) =>
  getJson<ConnectionDetail>(`/api/v1/connections/${encodeURIComponent(id)}`, {}, signal)

export const getAlternatives = (id: string, offset: number, signal?: AbortSignal) =>
  getJson<AlternativesPage>(`/api/v1/connections/${encodeURIComponent(id)}/alternatives`, { limit: 7, offset }, signal)

export const getImportance = (signal?: AbortSignal) => getJson<Importance>('/api/v1/model/importance', {}, signal)

export interface Validation {
  run_id: string
  threshold: number
  precision: number
  recall: number
  period: string
  source: string
}

export const getValidation = (signal?: AbortSignal) => getJson<Validation>('/api/v1/model/validation', {}, signal)

export interface HubSummary {
  hub: string
  scored: number
  high: number
  medium: number
  low: number
  high_rate: number
  alerts: number
  mean_route_arr_delay_min: number | null
  mean_hub_dep_late_rate: number | null
}

export interface HubPage {
  as_of: string
  day: string
  window_start: string | null
  window_end: string | null
  alerts_source: 'alerts' | 'scores'
  hubs: HubSummary[]
}

export const getHubs = (signal?: AbortSignal, asOf?: string) => getJson<HubPage>('/api/v1/hubs', { as_of: asOf }, signal)
