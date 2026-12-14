import { TabBar } from 'glisse'
import { useEffect, useState } from 'react'
import { getMeta, getValidation, type Connection, type HubSummary, type Level, type Meta, type Validation } from './api'
import { ReplayBar } from './ReplayBar'
import { ConnectionGroup, SORTS, type Sort } from './ConnectionList'
import { useHubs } from './useHubs'
import { LEVELS, LEVEL_LABEL } from './levels'
import { DetailView } from './DetailView'
import { HubMap } from './HubMap'
import { HubsView } from './HubsView'
import { ViewNav } from './ViewNav'
import { RouteSheet } from './RouteSheet'
import { useCounts } from './useCounts'
import { useGroup } from './useGroup'
import { cityOf } from './usMap'
import { decisionWindow, ratio, value } from './format'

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

// Contexte du modèle, lu dans l'API : seuil et niveaux. Précision et rappel de validation ne sont pas exposés par l'API.
const pct2 = (v: number) => `${(v * 100).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}\u00a0%`

function ModelFooter({ meta }: { meta: Meta | null }) {
  const [validation, setValidation] = useState<Validation | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getValidation(controller.signal).then(setValidation).catch(() => undefined)
    return () => controller.abort()
  }, [])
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

// Fiche de l'aéroport sélectionné sur la carte, ou du réseau entier. Rien n'est inventé : tout vient de /hubs.
function HubSummaryCard({ hubs, hub }: { hubs: HubSummary[]; hub: string }) {
  const one = hubs.find((h) => h.hub === hub)
  if (hubs.length === 0) return null
  const scored = hubs.reduce((n, h) => n + h.scored, 0)
  const high = hubs.reduce((n, h) => n + h.high, 0)
  const alerts = hubs.reduce((n, h) => n + h.alerts, 0)
  const n = (v: number) => v.toLocaleString('fr-FR')
  const stats: [string, string][] = one
    ? [
        ['Correspondances évaluées', n(one.scored)],
        ['Part en risque élevé (estimée)', ratio(one.high_rate)],
        ['Retard moyen des routes, 30 jours', value(one.mean_route_arr_delay_min, 'min')],
        ['Départs en retard, 30 jours', ratio(one.mean_hub_dep_late_rate)],
      ]
    : [
        ['Correspondances évaluées', n(scored)],
        ['Part en risque élevé (estimée)', ratio(scored ? high / scored : null)],
        ['Alertes émises', n(alerts)],
        ['Aéroports', n(hubs.length)],
      ]
  return (
    <section className="hubcard" aria-label="Résumé de l'aéroport">
      <h2>{one ? `${one.hub} — ${cityOf(one.hub)}` : 'Tous les aéroports'}</h2>
      <dl>
        {stats.map(([label, figure]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{figure}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

export default function App() {
  const route = useRoute()
  const [meta, setMeta] = useState<Meta | null>(null)
  const [hub, setHub] = useState(() => readRoute().hub ?? '')
  const [filter, setFilter] = useState<Filter>('all')
  const [selected, setSelected] = useState<Connection | null>(null)
  const [proposed, setProposed] = useState<ReadonlySet<string>>(new Set())
  const [sort, setSort] = useState<Sort>('score')
  const [clock, setClock] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)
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
  const high = useGroup('high', hub, listing && (filter === 'all' || filter === 'high'), asOf)
  const medium = useGroup('medium', hub, listing && (filter === 'all' || filter === 'medium'), asOf)
  const low = useGroup('low', hub, listing && (filter === 'all' || filter === 'low'), asOf)
  const groups = { high, medium, low }
  const counts = useCounts(hub, listing, asOf)
  const hubs = useHubs(asOf)
  const known = LEVELS.every((level) => counts[level] !== undefined)
  const total = LEVELS.reduce((n, level) => n + (counts[level] ?? 0), 0)
  const tabs = [
    { value: 'all', label: 'Tous les niveaux' },
    ...LEVELS.map((level) => ({
      value: level,
      label: counts[level] === undefined ? LEVEL_LABEL[level] : `${LEVEL_LABEL[level]} · ${counts[level]!.toLocaleString('fr-FR')}`,
    })),
  ]
  const visible = LEVELS.filter((level) => filter === 'all' || filter === level)


  const propose = (id: string) => setProposed((s) => new Set(s).add(id))
  const withdraw = (id: string) =>
    setProposed((s) => {
      const next = new Set(s)
      next.delete(id)
      return next
    })

  const nav = (
    <>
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
    </>
  )

  if (detailId !== null)
    return (
      <div className="app" data-glisse-backdrop>
        {nav}
        <DetailView id={detailId} proposed={proposed.has(detailId)} onPropose={propose} onWithdraw={withdraw} />
        <ModelFooter meta={meta} />
      </div>
    )

  return (
    <div className="app" data-glisse-backdrop>
      {nav}
      {route.airports ? (
        <HubsView asOf={asOf} />
      ) : (
      <main className="content dash">
      <div className="dash-left">
        <section className="page-hero">
          <h1>Correspondances en danger</h1>
          <p>
            Triées par probabilité estimée de correspondance manquée.
            {meta ? ` ${decisionWindow(meta.decision_time_min, meta.decision_time_max)}.` : ''}
          </p>
        </section>
        <dl className="kpis" aria-label="Chiffres clés de la sélection">
          <div>
            <dt>Correspondances</dt>
            <dd>{known ? total.toLocaleString('fr-FR') : '…'}</dd>
          </div>
          <div>
            <dt>Risque élevé</dt>
            <dd>{known ? (counts.high ?? 0).toLocaleString('fr-FR') : '…'}</dd>
          </div>
          <div>
            <dt>Part en risque élevé (estimée)</dt>
            <dd>{known && total > 0 ? ratio((counts.high ?? 0) / total) : '…'}</dd>
          </div>
        </dl>
        <HubMap hub={hub} hubs={hubs} />
        <HubSummaryCard hubs={hubs} hub={hub} />
      </div>
      <div className="dash-right">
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
            <ConnectionGroup key={level} level={level} group={groups[level]} proposed={proposed} sort={sort} onSelect={setSelected} />
          ))}
        </div>
      </div>
      </main>
      )}
      <ModelFooter meta={meta} />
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
