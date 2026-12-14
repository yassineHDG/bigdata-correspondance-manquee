import type { Flight } from './api'

const NBSP = ' '

export const percent = (score: number) => `${Math.round(score * 100)}${NBSP}%`

export const minutes = (value: number | null) => (value === null ? 'donnée indisponible' : `${Math.round(value)}${NBSP}min`)

export const flightName = (flight: Flight | null) =>
  flight && flight.airline && flight.number ? `${flight.airline}${NBSP}${flight.number}` : 'vol indisponible'

export const flightRoute = (flight: Flight | null) =>
  flight && flight.origin && flight.dest ? `${flight.origin} → ${flight.dest}` : 'trajet indisponible'

export const utcTime = (iso: string | null) =>
  iso ? `${new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })}${NBSP}UTC` : 'donnée indisponible'
