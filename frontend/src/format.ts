import type { Flight } from './api'

const NBSP = ' '

export const percent = (score: number) => `${Math.round(score * 100)}${NBSP}%`

export const minutes = (value: number | null) => (value === null ? 'donnée indisponible' : `${Math.round(value)}${NBSP}min`)

export const flightName = (flight: Flight | null) =>
  flight && flight.airline && flight.number ? `${flight.airline}${NBSP}${flight.number}` : 'vol indisponible'

export const flightRoute = (flight: Flight | null) =>
  flight && flight.origin && flight.dest ? `${flight.origin} → ${flight.dest}` : 'trajet indisponible'

// Trajet complet d'une correspondance : origine, aéroport de correspondance, destination.
export const connectionRoute = (c: { in_flight: Flight | null; out_flight: Flight | null; hub: string }) =>
  c.in_flight?.origin && c.out_flight?.dest ? `${c.in_flight.origin} → ${c.hub} → ${c.out_flight.dest}` : 'trajet indisponible'

export const utcTime = (iso: string | null) =>
  iso ? `${new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })}${NBSP}UTC` : 'donnée indisponible'

// Durée lisible : 45 min, 9 h 27, 2 j 14 h. Au-delà d'un jour, les minutes brutes restent entre parenthèses.
export function duration(min: number | null | undefined): string {
  if (min === null || min === undefined) return 'donnée indisponible'
  const total = Math.round(Math.abs(min))
  const sign = min < 0 ? '-' : ''
  const [d, h, m] = [Math.floor(total / 1440), Math.floor((total % 1440) / 60), total % 60]
  if (d > 0) return `${sign}${d}${NBSP}j ${h}${NBSP}h (${total.toLocaleString('fr-FR')}${NBSP}min)`
  if (h > 0) return `${sign}${h}${NBSP}h${NBSP}${String(m).padStart(2, "0")}`
  return `${sign}${m}${NBSP}min`
}

// Écart entre deux horaires prévus : « 2 h 15 plus tard » ou « 40 min plus tôt ».
export function gap(fromIso: string | null | undefined, toIso: string | null | undefined, later = 'plus tard', earlier = 'plus tôt'): string {
  if (!fromIso || !toIso) return 'donnée indisponible'
  const min = Math.round((Date.parse(toIso) - Date.parse(fromIso)) / 60000)
  if (min === 0) return 'à la même heure'
  return `${duration(Math.abs(min))} ${min > 0 ? later : earlier}`
}

// Même libellé partout : fenêtre des décisions du rejeu.
export function decisionWindow(min: string | null | undefined, max: string | null | undefined): string {
  if (!min || !max) return 'Fenêtre de décision : donnée indisponible'
  const day = new Date(max).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
  const hm = (iso: string) => new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })
  return `Fenêtre de décision du rejeu : ${hm(min)} à ${hm(max)} UTC, le ${day}`
}

export const UNAVAILABLE = 'donnée indisponible'

export const value = (v: number | string | null | undefined, unit = '') =>
  v === null || v === undefined ? UNAVAILABLE : `${typeof v === 'number' ? v.toLocaleString('fr-FR', { maximumFractionDigits: 1 }) : v}${unit ? `${NBSP}${unit}` : ''}`

export const ratio = (v: number | string | null | undefined) =>
  typeof v === 'number' ? `${(v * 100).toLocaleString('fr-FR', { maximumFractionDigits: 1 })}${NBSP}%` : UNAVAILABLE

export const yesNo = (v: number | string | null | undefined, yes: string, no: string) =>
  v === null || v === undefined ? UNAVAILABLE : Number(v) === 1 ? yes : no
