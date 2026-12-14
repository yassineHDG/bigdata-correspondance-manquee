import { TabBar } from 'glisse'
import { useEffect, useState } from 'react'
import { getMeta, type Connection, type Meta, type Validation } from './api'
import { ReplayBar } from './ReplayBar'
import { ConnectionGroup, SORTS, type Sort } from './ConnectionList'
import { useHubs } from './useHubs'
import { LEVELS, LEVEL_LABEL } from './levels'
import { DetailView } from './DetailView'
import { ExposedCard, HubCard, ImportanceCard, Kpis, ModelCard, TimelineCard, useValidation, type Filter } from './Dashboard'
import { HubMap } from './HubMap'
import { HubsView } from './HubsView'
import { ViewNav } from './ViewNav'
import { RouteSheet } from './RouteSheet'
import { useCounts } from './useCounts'
import { useGroup } from './useGroup'
import { cityOf } from './usMap'
import { decisionWindow } from './format'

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

// Contexte du modèle, lu dans l'API : seuil et niveaux. Précision et rappel de validation ne sont pas exposés par l'API.
const pct2 = (v: number) => `${(v * 100).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}\u00a0%`

// Contexte du modèle, lu dans l'API : seuil, niveaux, précision et rappel de la validation.
function ModelFooter({ meta, validation }: { meta: Meta | null; validation: Validation | null }) {
  if (!meta || typeof meta.threshold !== 'number') return null
  const n = (v: number) => v.toLocaleString('fr-FR', { maximumFractionDigits: 3 })
  return (
    <footer className="model-foot">
      <h2>À propos du modèle</h2>
      <p>
        Les probabilités sont estimées par le modèle, pas constatées. Seuil d'alerte : {n(meta.threshold)}. Risque élevé : à partir de {n(meta.threshold)}. Risque moyen : de {n(meta.medium_min)} à moins de{' '}
        {n(meta.threshold)}. Risque faible : moins de {n(meta.medium_min)}.
      </p>
      {validation && (
        <p>
          Sur la {validation.period}, au seuil {n(validation.threshold)} : précision {pct2(validation.precision)}, rappel {pct2(validation.recall)}. Ces mesures viennent de la validation, pas du test. {validation.source}
        </p>
      )}
      <p>{decisionWindow(meta.decision_time_min, meta.decision_time_max)}. Exécution {meta.run_id.slice(0, 8)}.</p>
    </footer>
  )
}

export default function App() {
  const route = useRoute()
  const [meta, setMeta] = useState<Meta | null>(null)
  const [hub, setHub] = useState(() => readRoute().hub ?? '')
  const [filter, setFilter] = useState<Filter>('all')
  const [selected, setSelected] = useState<Connection | null>(null)
  const [from, setFrom] = useState<DOMRect | null>(null)
  const [proposed, setProposed] = useState<ReadonlySet<string>>(new Set())
  const [sort, setSort] = useState<Sort>('score')
  const [clock, setClock] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)
  const validation = useValidation()
  // Sans horloge choisie, ou à la dernière décision, l'API répond à l'instant le plus récent du rejeu.
  const asOf = clock && meta && clock !== meta.decision_time_max ? clock : undefined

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
  const high = useGroup('high', hub, listing, asOf)
  const medium = useGroup('medium', hub, listing, asOf)
  const low = useGroup('low', hub, listing, asOf)
  const groups = { high, medium, low }
  const counts = useCounts(hub, listing, asOf)
  const hubs = useHubs(asOf)
  const tabs = [
    { value: 'all', label: 'Tous les niveaux' },
    ...LEVELS.map((level) => ({
      value: level,
      label: counts[level] === undefined ? LEVEL_LABEL[level] : `${LEVEL_LABEL[level]} · ${counts[level]!.toLocaleString('fr-FR')}`,
    })),
  ]
  const visible = LEVELS.filter((level) => filter === 'all' || filter === level)

  const select = (c: Connection, rect?: DOMRect) => {
    setFrom(rect ?? null)
    setSelected(c)
  }
  const propose = (id: string) => setProposed((s) => new Set(s).add(id))
  const withdraw = (id: string) =>
    setProposed((s) => {
      const next = new Set(s)
      next.delete(id)
      return next
    })
  const replay = () => {
    if (!meta?.decision_time_min) return
    setClock(meta.decision_time_min)
    setPlaying(true)
  }

  const band = (
    <div className={`band${listing ? ' band-home' : ''}`}>
      <ReplayBar meta={meta} clock={clock} setClock={setClock} playing={playing} setPlaying={setPlaying} />
      <header className="nav">
        <div className="nav-inner">
          <ViewNav current={route.airports ? 'airports' : 'connections'} />
          {listing && (
            <label className="hub">
              <span className="hub-select">
                <select aria-label="Aéroport" value={hub} onChange={(event) => setHub(event.target.value)}>
                  <option value="">Tous les aéroports</option>
                  {(meta?.hubs ?? []).map((code) => (
                    <option key={code} value={code}>
                      {cityOf(code) ? `${code} — ${cityOf(code)}` : code}
                    </option>
                  ))}
                </select>
              </span>
            </label>
          )}
        </div>
      </header>
      {listing && (
        <section className="band-hero" aria-label="Présentation">
          <div>
            <h1>Correspondances en danger</h1>
            <p>
              Triées par probabilité estimée de correspondance manquée.
              {meta ? ` ${decisionWindow(meta.decision_time_min, meta.decision_time_max)}.` : ''}
            </p>
          </div>
          <div className="band-actions">
            <button type="button" className="pill-ghost" onClick={replay}>
              Revoir le rejeu
            </button>
            <a className="pill-solid" href="#/aeroports">
              Voir les aéroports
            </a>
          </div>
        </section>
      )}
    </div>
  )

  if (detailId !== null)
    return (
      <div className="app" data-glisse-backdrop>
        {band}
        <DetailView id={detailId} proposed={proposed.has(detailId)} onPropose={propose} onWithdraw={withdraw} />
        <ModelFooter meta={meta} validation={validation} />
      </div>
    )

  return (
    <div className="app" data-glisse-backdrop>
      {band}
      {route.airports ? (
        <HubsView asOf={asOf} />
      ) : (
        <main className="content home">
          <Kpis counts={counts} filter={filter} onFilter={setFilter} />
          <div className="bento">
            <div className="bento-left">
            <section className="card card-map" aria-labelledby="map-title">
              <h2 id="map-title">Où ça se passe</h2>
              <p className="card-sub">Un clic sur un aéroport filtre la liste.</p>
              <HubMap hub={hub} hubs={hubs} />
            </section>
            <TimelineCard meta={meta} clock={clock} setClock={setClock} />
            </div>
            <HubCard hubs={hubs} hub={hub} />
            <ModelCard meta={meta} validation={validation} />
            <ExposedCard items={high.items} onSelect={select} />
            <ImportanceCard />
          </div>
          <div className="local">
            <nav className="tabs" aria-label="Niveau de risque">
              <TabBar className="level-tabs" items={tabs} value={filter} onValueChange={(value) => setFilter(value as Filter)} />
            </nav>
            <label className="sort">
              <span>Trier par</span>
              <span className="hub-select">
                <select value={sort} onChange={(event) => setSort(event.target.value as Sort)}>
                  {SORTS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </span>
            </label>
          </div>
          {sort !== 'score' && <p className="note">Ce tri porte sur les correspondances déjà affichées de chaque groupe.</p>}
          <div className="lists">
            {visible.map((level) => (
              <ConnectionGroup key={level} level={level} group={groups[level]} proposed={proposed} sort={sort} onSelect={select} />
            ))}
          </div>
        </main>
      )}
      <ModelFooter meta={meta} validation={validation} />
      <RouteSheet
        connection={selected}
        proposed={selected ? proposed.has(selected.connection_id) : false}
        from={from}
        onPropose={propose}
        onWithdraw={withdraw}
        onClose={() => setSelected(null)}
      />
    </div>
  )
}
