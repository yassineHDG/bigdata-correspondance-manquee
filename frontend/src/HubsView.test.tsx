import { render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { BANNER_TEXT } from './Banner'
import type { HubPage, HubSummary } from './api'

// Données de test écrites ici, jamais servies en démo.
const hub = (code: string, high: number, medium: number, low: number, extra: Partial<HubSummary> = {}): HubSummary => ({
  hub: code, scored: high + medium + low, high, medium, low, high_rate: high / (high + medium + low), alerts: high,
  mean_route_arr_delay_min: 12.34, mean_hub_dep_late_rate: 0.256, ...extra,
})
const page = (hubs: HubSummary[]): HubPage => ({
  as_of: '2024-07-01T12:03:00Z', day: '2024-07-01', window_start: '2024-07-01T12:00:00Z', window_end: '2024-07-01T12:03:00Z',
  alerts_source: 'alerts', hubs,
})
const nine = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF', 'GGG', 'HHH', 'III'].map((code, i) => hub(code, 9 - i, 5, 20))

let calls: string[]
function mock(body: HubPage | 'error') {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? 'GET'} ${url}`)
    if (url.startsWith('/api/v1/hubs')) return body === 'error' ? new Response('', { status: 500 }) : Response.json(body)
    return Response.json({ hubs: ['ATL'], as_of: '', total: 0, items: [], next_cursor: null, run_id: '', threshold: 0.143, medium_min: 0.07, decision_time_min: null, decision_time_max: null, consistent: true })
  }))
}

beforeEach(() => {
  calls = []
  window.location.hash = '#/aeroports'
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
})
afterEach(() => { window.location.hash = '' })

describe('vue aéroports', () => {
  it('garde le bandeau, nomme la part comme une estimation et la navigation indique la vue courante', async () => {
    mock(page(nine))
    render(<App />)
    expect(screen.getByRole('note')).toHaveTextContent(BANNER_TEXT)
    expect(screen.getByRole('link', { name: 'Aéroports' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByText(/estimations du modèle, pas des retards constatés/)).toBeInTheDocument()
    expect(screen.getAllByText('Part en risque élevé (estimée)').length).toBeGreaterThan(0)
  })

  it('montre 7 aéroports puis le reste, avec les trois niveaux en libellé et en nombre', async () => {
    mock(page(nine))
    const { container } = render(<App />)
    await screen.findByText('AAA')
    expect(container.querySelectorAll('.hub-row')).toHaveLength(7)
    const first = container.querySelector('.hub-row') as HTMLElement
    for (const label of ['Risque élevé', 'Risque moyen', 'Risque faible']) expect(within(first).getByText(label)).toBeInTheDocument()
    await (await import('@testing-library/user-event')).default.click(screen.getByRole('button', { name: 'Afficher 2 de plus' }))
    expect(container.querySelectorAll('.hub-row')).toHaveLength(9)
    expect(container.textContent).not.toMatch(/rebook|\bsûr/i)
  })

  it('affiche « donnée indisponible » pour une moyenne absente, jamais zéro', async () => {
    mock(page([hub('ATL', 1, 1, 1, { mean_route_arr_delay_min: null, mean_hub_dep_late_rate: null })]))
    render(<App />)
    await screen.findByText('ATL')
    expect(screen.getAllByText('donnée indisponible')).toHaveLength(2)
  })

  it('dit « donnée indisponible » quand l\'API est en panne et n\'envoie que des GET', async () => {
    mock('error')
    render(<App />)
    expect(await screen.findByText(/l'API de lecture ne répond pas/)).toBeInTheDocument()
    expect(calls.every((c) => c.startsWith('GET '))).toBe(true)
  })

  it('le lien d\'un aéroport ouvre la liste filtrée sur cet aéroport', async () => {
    mock(page([hub('ATL', 1, 1, 1)]))
    render(<App />)
    const link = await screen.findByRole('link', { name: 'Voir les correspondances de ATL' })
    expect(link).toHaveAttribute('href', '#/?hub=ATL')
  })

  it('la liste ouverte depuis un aéroport interroge l\'API avec ce hub', async () => {
    mock(page([]))
    window.location.hash = '#/?hub=ATL'
    render(<App />)
    await screen.findByRole('heading', { name: 'Correspondances en danger' })
    expect(await screen.findByLabelText('Aéroport')).toHaveValue('ATL')
    expect(calls.some((c) => c.includes('/api/v1/connections') && c.includes('hub=ATL'))).toBe(true)
  })
})
