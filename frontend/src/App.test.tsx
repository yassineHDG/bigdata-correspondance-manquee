import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { BANNER_TEXT } from './Banner'
import type { Connection, Level, Page } from './api'

// Lignes de test écrites ici, jamais servies en démo : les écrans réels lisent l'API.
const flight = (airline: string, number: string, origin: string, dest: string) => ({
  airline, number, origin, dest, scheduled_departure: '2024-07-01T14:00:00Z', scheduled_arrival: '2024-07-01T16:00:00Z',
})
const connection = (id: string, level: Level, score: number): Connection => ({
  connection_id: id, hub: 'ATL', decision_time: '2024-07-01T12:00:00Z', score, level, alert: level === 'high',
  layover_margin_min: 12, in_flight: flight('DL', `1${id}`, 'JFK', 'ATL'), out_flight: flight('AA', `2${id}`, 'ATL', 'LAX'),
})
const page = (items: Connection[], total = items.length, next: string | null = null): Page => ({
  as_of: '2024-07-01T12:03:00Z', total, items, next_cursor: next,
})

let calls: string[]

// La fenêtre de la correspondance s'ouvre au clic sur une ligne.
async function openFirstRow() {
  const high = await screen.findByRole('region', { name: 'Risque élevé' })
  await userEvent.click(high.querySelector('.row') as HTMLElement)
  return screen.findByRole('dialog')
}

function mockApi(overrides: Partial<Record<Level, Page>> = {}) {
  const pages: Record<Level, Page> = {
    high: page([connection('01', 'high', 0.52), connection('02', 'high', 0.2)], 1041, 'next-high'),
    medium: page([connection('03', 'medium', 0.1)]),
    low: page([connection('04', 'low', 0.03)]),
    ...overrides,
  }
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? 'GET'} ${url}`)
    if (url.startsWith('/api/v1/meta')) return Response.json({ hubs: ['ATL', 'ORD'] })
    if (url.startsWith('/api/v1/hubs')) return Response.json({ hubs: [] })
    const level = new URL(url, 'http://x').searchParams.get('level') as Level
    return Response.json(pages[level])
  }))
}

beforeEach(() => {
  calls = []
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
})

describe('vue « Correspondances en danger »', () => {
  it('affiche le bandeau de démonstration, même si l\'API est en panne', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('', { status: 500 })))
    render(<App />)
    expect(screen.getByRole('note')).toHaveTextContent(BANNER_TEXT)
    expect(BANNER_TEXT).toBe('Démonstration - flux rejoué à partir de données historiques, passagers fictifs')
    expect((await screen.findAllByText(/Donnée indisponible/)).length).toBe(3)
    expect(screen.getByRole('note')).toBeInTheDocument()
  })

  it('n\'emploie jamais « Rebooker » ni « sûr », et nomme le bouton « Proposer à l\'opérateur »', async () => {
    mockApi()
    const { container } = render(<App />)
    await openFirstRow()
    await screen.findByRole('button', { name: /Proposer à l'opérateur/ })
    const text = container.textContent ?? ''
    expect(text).not.toMatch(/rebook|réserv(er|ez)\b|\bsûr/i)
    expect(screen.queryByRole('button', { name: /rebook/i })).toBeNull()
    expect(text).toContain("aucune réservation n'est faite")
  })

  it('libelle le pourcentage « probabilité estimée » et le niveau « Risque faible »', async () => {
    mockApi()
    render(<App />)
    await screen.findByText('Risque faible', { selector: 'h2' })
    await openFirstRow()
    expect(screen.getAllByText('Probabilité estimée').length).toBeGreaterThan(0)
    expect(screen.getByTestId('panel-score').closest('aside')).toHaveTextContent('probabilité estimée')
  })

  it('porte chaque niveau par un libellé et une icône, pas par la couleur seule', async () => {
    mockApi()
    const { container } = render(<App />)
    await screen.findByText('Risque faible', { selector: 'h2' })
    const badges = [...container.querySelectorAll('.level')]
    expect(badges.length).toBeGreaterThan(0)
    for (const badge of badges) {
      expect(badge.querySelector('svg')).not.toBeNull()
      expect(badge.textContent).toMatch(/^Risque (élevé|moyen|faible)$/)
    }
    const shapes = new Set(['high', 'medium', 'low'].map((l) => container.querySelector(`.level-${l} svg`)?.innerHTML))
    expect(shapes.size).toBe(3) // trois icônes distinctes
  })

  it('trie par ordre de l\'API, limite à 7 lignes par groupe et charge la suite avec le curseur', async () => {
    mockApi()
    render(<App />)
    const high = await screen.findByRole('region', { name: 'Risque élevé' })
    expect(high.querySelectorAll('.row')).toHaveLength(2)
    expect(calls).toContain('GET /api/v1/connections?level=high&limit=7')
    await userEvent.click(within(high).getByRole('button', { name: /Afficher/ }))
    await waitFor(() => expect(calls.some((c) => c.includes('level=high') && c.includes('cursor=next-high'))).toBe(true))
  })

  it('« Proposer à l\'opérateur » n\'écrit rien : aucune requête hors GET, et la proposition se retire', async () => {
    mockApi()
    render(<App />)
    await openFirstRow()
    await userEvent.click(await screen.findByRole('button', { name: "Proposer à l'opérateur" }))
    expect(await screen.findByRole('status')).toHaveTextContent("Proposée à l'opérateur")
    expect(calls.every((c) => c.startsWith('GET '))).toBe(true)
    await userEvent.click(screen.getByRole('button', { name: 'Retirer la proposition' }))
    expect(screen.getByRole('button', { name: "Proposer à l'opérateur" })).toBeInTheDocument()
  })

  it('filtre par aéroport avec le paramètre hub', async () => {
    mockApi()
    render(<App />)
    await screen.findByRole('option', { name: /ORD/ })
    await userEvent.selectOptions(screen.getByLabelText('Aéroport'), 'ORD')
    await waitFor(() => expect(calls.some((c) => c.includes('hub=ORD') && c.includes('level=medium'))).toBe(true))
  })

  it('affiche les totaux par niveau dans le contrôle segmenté', async () => {
    mockApi()
    render(<App />)
    expect(await screen.findByRole('tab', { name: /Risque élevé · 1\s041/ })).toBeInTheDocument()
    expect(calls).toContain('GET /api/v1/connections?level=medium&limit=1')
  })

  it('ne répète pas le badge de niveau sur chaque ligne : titre de groupe avec icône, niveau lu par les lecteurs d\'écran', async () => {
    mockApi()
    render(<App />)
    const high = await screen.findByRole('region', { name: 'Risque élevé' })
    expect(high.querySelector('h2 svg')).not.toBeNull()
    const row = high.querySelector('.row') as HTMLElement
    expect(row.querySelector('.level')).toBeNull()
    expect(row.querySelector('.sr-only')).toHaveTextContent('Risque élevé')
    expect(row.querySelector('.gauge')).toHaveAttribute('aria-hidden', 'true')
  })

  it('ouvre une fenêtre avec la carte du trajet, colorée par niveau, et la ferme avec Échap', async () => {
    mockApi()
    render(<App />)
    const dialog = await openFirstRow()
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    const map = within(dialog).getByRole('img', { name: /Carte du trajet JFK, ATL, LAX, risque élevé/ })
    expect(map.closest('figure')).toHaveAttribute('data-level', 'high')
    expect(within(dialog).getAllByText('Risque élevé').length).toBeGreaterThan(0)
    await userEvent.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('montre la fenêtre de correspondance : arrivée, marge au centre, départ', async () => {
    mockApi()
    render(<App />)
    await openFirstRow()
    const timeline = await screen.findByRole('list', { name: 'Fenêtre de correspondance' })
    const items = [...timeline.querySelectorAll('li')].map((li) => li.textContent)
    expect(items[0]).toMatch(/^Arrivée à ATL/)
    expect(items[1]).toMatch(/^Marge estimée 12\smin/)
    expect(items[2]).toMatch(/^Départ de ATL/)
  })
})
