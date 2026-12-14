import { TabBar } from 'glisse'
import { useEffect, useState } from 'react'
import { getMeta, type Connection, type Level, type Meta } from './api'
import { Banner } from './Banner'
import { ConnectionGroup } from './ConnectionList'
import { LEVELS, LEVEL_LABEL } from './levels'
import { DetailView } from './DetailView'
import { HubMap } from './HubMap'
import { HubsView } from './HubsView'
import { ViewNav } from './ViewNav'
import { RouteSheet } from './RouteSheet'
import { useCounts } from './useCounts'
import { useGroup } from './useGroup'
import { utcTime } from './format'

type Filter = 'all' | Level

// Routage par ancre : #/connexion/<identifiant>. Le bouton Retour du navigateur fonctionne (loi de Jakob).
// #/aeroports : vue des aéroports. #/?hub=ATL : liste filtrée sur un aéroport.
interface Route {
  detailId: string | null
  airports: boolean
  hub: string | null
}

function readRoute(): Route {
  const hash = window.location.hash
  const detail = /^#\/connexion\/(.+)$/.exec(hash)
  const hub = /^#\/\?hub=([A-Za-z0-9]+)$/.exec(hash)
  return { detailId: detail ? decodeURIComponent(detail[1]) : null, airports: hash === '#/aeroports', hub: hub ? hub[1] : null }
}

function useRoute(): Route {
  const [route, setRoute] = useState(readRoute)
  useEffect(() => {
    const onChange = () => setRoute(readRoute())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}

export default function App() {
  const route = useRoute()
  const [meta, setMeta] = useState<Meta | null>(null)
  const [hub, setHub] = useState(() => readRoute().hub ?? '')
  const [filter, setFilter] = useState<Filter>('all')
  const [selected, setSelected] = useState<Connection | null>(null)
  const [proposed, setProposed] = useState<ReadonlySet<string>>(new Set())

  useEffect(() => {
    if (route.hub) setHub(route.hub)
  }, [route.hub])

  // Quitter la liste (détail, aéroports) ferme la fenêtre : elle ne doit pas rouvrir au retour.
  useEffect(() => {
    if (route.detailId !== null || route.airports) setSelected(null)
  }, [route.detailId, route.airports])

  useEffect(() => {
    const controller = new AbortController()
    getMeta(controller.signal).then(setMeta).catch(() => undefined)
    return () => controller.abort()
  }, [])

  const detailId = route.detailId
  const listing = detailId === null && !route.airports
  const high = useGroup('high', hub, listing && (filter === 'all' || filter === 'high'))
  const medium = useGroup('medium', hub, listing && (filter === 'all' || filter === 'medium'))
  const low = useGroup('low', hub, listing && (filter === 'all' || filter === 'low'))
  const groups = { high, medium, low }
  const counts = useCounts(hub, listing)
  const tabs = [
    { value: 'all', label: 'Tous les niveaux' },
    ...LEVELS.map((level) => ({
      value: level,
      label: counts[level] === undefined ? LEVEL_LABEL[level] : `${LEVEL_LABEL[level]} · ${counts[level]!.toLocaleString('fr-FR')}`,
    })),
  ]
  const visible = LEVELS.filter((level) => filter === 'all' || filter === level)

  const asOf = [high, medium, low].find((g) => g.asOf)?.asOf ?? null

  const propose = (id: string) => setProposed((s) => new Set(s).add(id))
  const withdraw = (id: string) =>
    setProposed((s) => {
      const next = new Set(s)
      next.delete(id)
      return next
    })

  const nav = (
    <>
      <div role="region" aria-label="Mention de démonstration">
        <Banner />
      </div>
      <header className="nav">
        <div className="nav-inner">
          <ViewNav current={route.airports ? 'airports' : 'connections'} />
          {listing && (
            <label className="hub">
              <span className="sr-only">Aéroport</span>
              <span className="hub-select">
                <select value={hub} onChange={(event) => setHub(event.target.value)}>
                  <option value="">Tous les aéroports</option>
                  {(meta?.hubs ?? []).map((code) => (
                    <option key={code} value={code}>
                      {code}
                    </option>
                  ))}
                </select>
              </span>
            </label>
          )}
        </div>
      </header>
    </>
  )

  if (detailId !== null)
    return (
      <div className="app" data-glisse-backdrop>
        {nav}
        <DetailView id={detailId} proposed={proposed.has(detailId)} onPropose={propose} onWithdraw={withdraw} />
      </div>
    )

  return (
    <div className="app" data-glisse-backdrop>
      {nav}
      {route.airports ? (
        <HubsView />
      ) : (
      <main className="content">
      <section className="hero">
        <h1>Correspondances en danger</h1>
        <p>
          Triées par probabilité estimée de correspondance manquée.
          {asOf ? ` Horloge du rejeu : ${utcTime(asOf)}.` : ''}
        </p>
      </section>
      <HubMap hub={hub} />
      <div className="local">
        <nav className="tabs" aria-label="Niveau de risque">
          <TabBar className="level-tabs" items={tabs} value={filter} onValueChange={(value) => setFilter(value as Filter)} />
        </nav>
      </div>
      <div className="lists">
        {visible.map((level) => (
          <ConnectionGroup key={level} level={level} group={groups[level]} proposed={proposed} onSelect={setSelected} />
        ))}
      </div>
      </main>
      )}
      <RouteSheet
        connection={selected}
        proposed={selected ? proposed.has(selected.connection_id) : false}
        onPropose={propose}
        onWithdraw={withdraw}
        onClose={() => setSelected(null)}
      />
    </div>
  )
}
