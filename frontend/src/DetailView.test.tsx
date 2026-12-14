import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { BANNER_TEXT } from './Banner'
import type { AlternativesPage, ConnectionDetail } from './api'
import { factorGroups } from './DetailView'

// Données de test écrites ici, jamais servies en démo.
const flight = (airline: string, number: string, origin: string, dest: string) => ({
  airline, number, origin, dest, scheduled_departure: '2024-07-01T14:00:00Z', scheduled_arrival: '2024-07-01T16:00:00Z',
})
const detail = (outCarrier = 'AA'): ConnectionDetail => ({
  connection_id: 'c1', hub: 'ATL', decision_time: '2024-07-01T12:00:00Z', score: 0.52, level: 'high', alert: true,
  layover_margin_min: 12, in_origin: 'JFK', out_dest: 'LAX', in_carrier: 'DL', out_carrier: outCarrier,
  in_flight: flight('DL', '101', 'JFK', 'ATL'), out_flight: flight(outCarrier, '202', 'ATL', 'LAX'),
  features: { sched_layover_min: 57, mct_min: 45, layover_margin_min: 12, prev_leg_arrived: 0, prev_leg_arr_delay_min: null,
    sched_turnaround_min: 70, route_arr_delay_mean_30d: 4.5, hub_hour_dep_delay_rate_30d: 0.21, route_cancel_rate_30d: 0.01,
    origin_wx_wind_kt: 8, origin_wx_visibility_mi: 10, origin_wx_thunder: 0, origin_wx_age_min: 20,
    hub_wx_wind_kt: null, hub_wx_visibility_mi: null, hub_wx_thunder: null, hub_wx_age_min: null },
})
const alternatives = (available = true, total = 2): AlternativesPage => ({
  connection_id: 'c1', availability_verified: false, source_available: available, total,
  items: available ? [{ flight_id: 'a1', airline: 'AA', number: '300', origin: 'ATL', dest: 'LAX', scheduled_departure: '2024-07-01T15:00:00Z', scheduled_arrival: '2024-07-01T19:00:00Z' },
    { flight_id: 'a2', airline: 'DL', number: '400', origin: 'ATL', dest: 'LAX', scheduled_departure: '2024-07-01T17:00:00Z', scheduled_arrival: '2024-07-01T21:00:00Z' }] : [],
  next_offset: null,
})
const importance = { label: 'importance globale du modèle', source: 's', families: [
  { key: 'rotation', label: "Rotation de l'avion", share: 0.405 }, { key: 'other', label: 'Autres', share: 0.595 }] }

let calls: string[]
function mock(options: { carrier?: string; alternativesAvailable?: boolean } = {}) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? 'GET'} ${url}`)
    if (url.includes('/alternatives')) return Response.json(alternatives(options.alternativesAvailable ?? true))
    if (url.startsWith('/api/v1/model/importance')) return Response.json(importance)
    if (url.startsWith('/api/v1/connections/')) return Response.json(detail(options.carrier))
    return Response.json({ hubs: [], as_of: '', total: 0, items: [], next_cursor: null })
  }))
}

beforeEach(() => {
  calls = []
  window.location.hash = '#/connexion/c1'
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
})
afterEach(() => { window.location.hash = '' })

describe('vue détail', () => {
  it('garde le bandeau et nomme les valeurs comme des valeurs, pas des contributions', async () => {
    mock()
    render(<App />)
    expect(screen.getByRole('note')).toHaveTextContent(BANNER_TEXT)
    await screen.findByRole('heading', { name: "Valeurs à l'instant de décision" })
    expect(screen.getByText(/Ce ne sont pas des contributions du modèle/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Importance globale du modèle' })).toBeInTheDocument()
    expect(await screen.findByText(/n'explique pas cette prédiction/)).toBeInTheDocument()
  })

  it('marque chaque suggestion « disponibilité non vérifiée » et ne promet aucune réservation', async () => {
    mock()
    const { container } = render(<App />)
    const section = await screen.findByRole('region', { name: 'Suggestions à valider par un opérateur' })
    expect(await within(section).findAllByText('disponibilité non vérifiée')).toHaveLength(2)
    expect(container.textContent).not.toMatch(/rebook|réserv(er|ez)\b|\bsûr/i)
    expect(screen.getByRole('button', { name: "Proposer à l'opérateur" })).toBeInTheDocument()
    expect(calls.every((c) => c.startsWith('GET '))).toBe(true)
  })

  it('signale « non protégée » seulement comme conditionnel quand les compagnies diffèrent', async () => {
    mock({ carrier: 'AA' })
    render(<App />)
    expect(await screen.findByTestId('ticket-note')).toHaveTextContent(/si les billets sont séparés, la correspondance est non protégée/)
  })

  it('ne déduit rien quand les compagnies sont les mêmes', async () => {
    mock({ carrier: 'DL' })
    render(<App />)
    expect(await screen.findByTestId('ticket-note')).toHaveTextContent('Type de billet : donnée indisponible.')
  })

  it('dit « donnée indisponible » quand la tranche Silver est absente', async () => {
    mock({ alternativesAvailable: false })
    render(<App />)
    expect(await screen.findByText(/tranche Silver des alternatives n'est pas chargée/)).toBeInTheDocument()
  })

  it('affiche chaque valeur manquante comme « donnée indisponible », par groupe de 7 lignes au plus', () => {
    const groups = factorGroups(detail())
    expect(groups.every((g) => g.rows.length <= 7)).toBe(true)
    expect(groups.flatMap((g) => g.rows).filter(([, v]) => v === 'donnée indisponible').length).toBeGreaterThanOrEqual(5)
  })

  it('le lien Retour revient à la liste', async () => {
    mock()
    render(<App />)
    await userEvent.click(await screen.findByRole('link', { name: 'Retour à la liste' }))
    expect(window.location.hash).toBe('#/')
  })
})
