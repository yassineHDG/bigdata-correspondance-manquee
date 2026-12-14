import { useEffect, useState } from 'react'
import {
  getAlternatives, getDetail, getImportance,
  type Alternative, type ConnectionDetail, type FeatureValue, type Importance,
} from './api'
import { duration, flightName, flightRoute, gap, minutes, percent, ratio, utcTime, value, yesNo } from './format'
import { ScorePanel } from './ScorePanel'

type Load<T> = { status: 'loading' } | { status: 'error' } | { status: 'ready'; data: T }

function useLoad<T>(load: (signal: AbortSignal) => Promise<T>, key: string): Load<T> {
  const [state, setState] = useState<Load<T>>({ status: 'loading' })
  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading' })
    load(controller.signal)
      .then((data) => setState({ status: 'ready', data }))
      .catch(() => {
        if (!controller.signal.aborted) setState({ status: 'error' })
      })
    return () => controller.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])
  return state
}

const weather = (f: Record<string, FeatureValue>, side: 'origin' | 'hub') => [
  ['Vent', value(f[`${side}_wx_wind_kt`], 'kt')],
  ['Visibilité', value(f[`${side}_wx_visibility_mi`], 'mi')],
  ['Orage', yesNo(f[`${side}_wx_thunder`], 'signalé', 'non signalé')],
  ['Âge du rapport', value(f[`${side}_wx_age_min`], 'min')],
]

// Valeurs connues à l'instant de décision, jamais des contributions du modèle. Au plus 7 lignes par groupe.
export function factorGroups(d: ConnectionDetail): { title: string; rows: string[][] }[] {
  const f = d.features
  return [
    {
      title: "Rotation de l'avion",
      rows: [
        ['Vol précédent arrivé avant la décision', yesNo(f.prev_leg_arrived, 'oui', 'non connu')],
        ['Retard réel du vol précédent', value(f.prev_leg_arr_delay_min, 'min')],
        ['Temps prévu au sol entre les deux vols de l\u2019avion', duration(typeof f.sched_turnaround_min === 'number' ? f.sched_turnaround_min : null)],
      ],
    },
    {
      title: 'Marge de correspondance',
      rows: [
        ['Escale prévue', value(f.sched_layover_min, 'min')],
        ['Temps minimal de correspondance', value(f.mct_min, 'min')],
        ['Marge estimée', minutes(d.layover_margin_min)],
      ],
    },
    { title: `Météo à ${d.in_flight?.origin ?? "l'origine"}`, rows: weather(f, 'origin') },
    { title: `Météo à ${d.hub}`, rows: weather(f, 'hub') },
    {
      title: 'Historique de la route, 30 jours',
      rows: [
        ["Retard moyen d'arrivée de la route", value(f.route_arr_delay_mean_30d, 'min')],
        ['Départs en retard au hub à cette heure', ratio(f.hub_hour_dep_delay_rate_30d)],
        ['Annulations de la route sortante', ratio(f.route_cancel_rate_30d)],
      ],
    },
  ]
}

function Factors({ detail }: { detail: ConnectionDetail }) {
  return (
    <section aria-labelledby="factors" className="block">
      <h2 id="factors">Valeurs à l'instant de décision</h2>
      <p className="note">Valeurs connues au départ prévu du vol entrant. Ce ne sont pas des contributions du modèle à cette prédiction.</p>
      <div className="factor-groups">
        {factorGroups(detail).map((group) => (
          <div key={group.title} className="factors">
            <h3 className="group-title">{group.title}</h3>
            <dl>
              {group.rows.map(([label, v]) => (
                <div key={label} className="factor-row">
                  <dt>{label}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </div>
    </section>
  )
}

function ImportanceBlock({ state }: { state: Load<Importance> }) {
  return (
    <section aria-labelledby="importance" className="block">
      <h2 id="importance">Importance globale du modèle</h2>
      {state.status === 'loading' && <p className="note">Chargement…</p>}
      {state.status === 'error' && <p className="note">Donnée indisponible.</p>}
      {state.status === 'ready' && (
        <>
          <p className="note">Part de chaque famille de variables dans le modèle entier. Elle n'explique pas cette prédiction.</p>
          <ul className="bars">
            {state.data.families.map((family) => (
              <li key={family.key}>
                <span>{family.label}</span>
                <span className="bar" aria-hidden="true">
                  <span style={{ transform: `scaleX(${family.share})` }} />
                </span>
                <strong>{ratio(family.share)}</strong>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function Suggestions({ id, carriersDiffer, inArrival, outArrival }: { id: string; carriersDiffer: boolean | null; inArrival: string | null; outArrival: string | null }) {
  const [items, setItems] = useState<Alternative[]>([])
  const [total, setTotal] = useState(0)
  const [next, setNext] = useState<number | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error' | 'missing'>('loading')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setStatus('loading')
    getAlternatives(id, 0, controller.signal)
      .then((page) => {
        setItems(page.items)
        setTotal(page.total)
        setNext(page.next_offset)
        setStatus(page.source_available ? 'ready' : 'missing')
      })
      .catch(() => !controller.signal.aborted && setStatus('error'))
    return () => controller.abort()
  }, [id])

  const more = () => {
    if (next === null) return
    setBusy(true)
    getAlternatives(id, next)
      .then((page) => {
        setItems((current) => [...current, ...page.items])
        setNext(page.next_offset)
      })
      .catch(() => setStatus('error'))
      .finally(() => setBusy(false))
  }

  return (
    <section aria-labelledby="suggestions" className="block suggestions">
      <h2 id="suggestions">Suggestions à valider par un opérateur</h2>
      <p className="note">Vols postérieurs du même jour sur la même route, triés par heure de départ. Les écarts comparent des horaires prévus, ce ne sont pas des retards constatés. Disponibilité non vérifiée : les sources ne contiennent aucune donnée de places.</p>
      {carriersDiffer !== null && (
        <p className="note" data-testid="ticket-note">
          {carriersDiffer
            ? 'Compagnies différentes : si les billets sont séparés, la correspondance est non protégée. Le type de billet n’est pas dans les données.'
            : 'Type de billet : donnée indisponible.'}
        </p>
      )}
      {status === 'loading' && <p className="note" role="status">Chargement des suggestions…</p>}
      {status === 'error' && <p className="note">Donnée indisponible : l'API de lecture ne répond pas.</p>}
      {status === 'missing' && <p className="note">Donnée indisponible : la tranche Silver des alternatives n'est pas chargée.</p>}
      {status === 'ready' && items.length === 0 && <p className="note">Aucun vol postérieur trouvé dans le périmètre Silver.</p>}
      {status === 'ready' && items.length > 0 && (
        <>
          <p className="count">{total.toLocaleString('fr-FR')} vols candidats</p>
          <ul className="alts">
            {items.map((alt) => (
              <li key={alt.flight_id}>
                <strong>{flightName(alt)}</strong>
                <span>{flightRoute(alt)}</span>
                <span>départ {utcTime(alt.scheduled_departure)}, arrivée {utcTime(alt.scheduled_arrival)}</span>
                <span className="gap">Arrivée prévue : {gap(outArrival, alt.scheduled_arrival)} que le vol d'origine</span>
                <span className="gap">Départ prévu : {gap(inArrival, alt.scheduled_departure, 'après', 'avant')} l'arrivée du vol entrant</span>
                <em>disponibilité non vérifiée</em>
              </li>
            ))}
          </ul>
          {next !== null && (
            <button type="button" className="more" onClick={more} disabled={busy}>
              {busy ? 'Chargement…' : 'Afficher plus'}
            </button>
          )}
        </>
      )}
    </section>
  )
}

interface Props {
  id: string
  proposed: boolean
  onPropose: (id: string) => void
  onWithdraw: (id: string) => void
}

export function DetailView({ id, proposed, onPropose, onWithdraw }: Props) {
  const detail = useLoad((signal) => getDetail(id, signal), id)
  const importance = useLoad((signal) => getImportance(signal), 'importance')
  const connection = detail.status === 'ready' ? detail.data : null
  const carriersDiffer = connection ? (connection.in_carrier && connection.out_carrier ? connection.in_carrier !== connection.out_carrier : null) : null

  return (
    <main className="content detail">
      <div className="top">
        <div>
          <a className="back" href="#/">Retour à la liste</a>
          <h1>{connection ? `${flightName(connection.in_flight)} puis ${flightName(connection.out_flight)}` : 'Correspondance'}</h1>
          {connection && (
            <p>
              {flightRoute(connection.in_flight)}, puis {flightRoute(connection.out_flight)}. Décision à {utcTime(connection.decision_time)}, probabilité estimée {percent(connection.score)}.
            </p>
          )}
        </div>
      </div>
      {detail.status === 'loading' && <p className="empty" role="status">Chargement de la correspondance…</p>}
      {detail.status === 'error' && <p className="empty">Donnée indisponible : correspondance introuvable ou API de lecture hors ligne.</p>}
      {connection && (
        <div className="layout">
          <div className="lists detail-main">
            <section aria-labelledby="schedule" className="block">
              <h2 id="schedule">Horaires prévus</h2>
              <dl className="factors">
                <div className="factor-row"><dt>Arrivée à {connection.hub}</dt><dd>{flightName(connection.in_flight)}, {utcTime(connection.in_flight?.scheduled_arrival ?? null)}</dd></div>
                <div className="factor-row"><dt>Départ de {connection.hub}</dt><dd>{flightName(connection.out_flight)}, {utcTime(connection.out_flight?.scheduled_departure ?? null)}</dd></div>
                <div className="factor-row"><dt>Instant de décision</dt><dd>{utcTime(connection.decision_time)}</dd></div>
              </dl>
            </section>
            <Factors detail={connection} />
            <ImportanceBlock state={importance} />
            <Suggestions
              id={id}
              carriersDiffer={carriersDiffer}
              inArrival={connection.in_flight?.scheduled_arrival ?? null}
              outArrival={connection.out_flight?.scheduled_arrival ?? null}
            />
          </div>
          <ScorePanel connection={connection} proposed={proposed} onPropose={onPropose} onWithdraw={onWithdraw} detailLink={false} />
        </div>
      )}
    </main>
  )
}
