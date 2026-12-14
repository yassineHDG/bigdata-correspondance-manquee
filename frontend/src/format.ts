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

export const UNAVAILABLE = 'donnée indisponible'

export const value = (v: number | string | null | undefined, unit = '') =>
  v === null || v === undefined ? UNAVAILABLE : `${typeof v === 'number' ? v.toLocaleString('fr-FR', { maximumFractionDigits: 1 }) : v}${unit ? `${NBSP}${unit}` : ''}`

export const ratio = (v: number | string | null | undefined) =>
  typeof v === 'number' ? `${(v * 100).toLocaleString('fr-FR', { maximumFractionDigits: 1 })}${NBSP}%` : UNAVAILABLE

export const yesNo = (v: number | string | null | undefined, yes: string, no: string) =>
  v === null || v === undefined ? UNAVAILABLE : Number(v) === 1 ? yes : no
