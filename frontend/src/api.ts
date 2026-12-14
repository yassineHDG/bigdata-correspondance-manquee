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
  params: { level: Level; hub?: string; cursor?: string | null; limit: number },
  signal?: AbortSignal,
) => getJson<Page>('/api/v1/connections', { ...params, cursor: params.cursor ?? undefined }, signal)
