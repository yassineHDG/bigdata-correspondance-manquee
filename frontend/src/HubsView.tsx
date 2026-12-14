import { useEffect, useState, type CSSProperties } from 'react'
import { getHubs, type HubPage, type HubSummary } from './api'
import { decisionWindow, ratio, value } from './format'
import { LEVELS, LevelBadge } from './levels'

const PAGE = 7

function Row({ hub, index }: { hub: HubSummary; index: number }) {
  return (
    <li className="hub-row" style={{ '--i': Math.min(index, 5) } as CSSProperties}>
      <div className="hub-code">
        <strong>{hub.hub}</strong>
        <span>{hub.scored.toLocaleString('fr-FR')} correspondances</span>
      </div>
      <div className="hub-levels">
        <ul className="level-counts" aria-label={`Répartition à ${hub.hub}`}>
          {LEVELS.map((level) => (
            <li key={level}>
              <LevelBadge level={level} />
              <strong>{hub[level].toLocaleString('fr-FR')}</strong>
            </li>
          ))}
        </ul>
        <span className="stack" aria-hidden="true">
          <span className="seg-high" style={{ flexGrow: hub.high }} />
          <span className="seg-medium" style={{ flexGrow: hub.medium }} />
          <span className="seg-low" style={{ flexGrow: hub.low }} />
        </span>
      </div>
      <dl className="hub-figures">
        <div>
          <dt>Part en risque élevé (estimée)</dt>
          <dd>{ratio(hub.high_rate)}</dd>
        </div>
        <div>
          <dt>Alertes émises</dt>
          <dd>{hub.alerts.toLocaleString('fr-FR')}</dd>
        </div>
        <div>
          <dt>Retard moyen des routes, 30 jours</dt>
          <dd>{value(hub.mean_route_arr_delay_min, 'min')}</dd>
        </div>
        <div>
          <dt>Départs en retard, 30 jours</dt>
          <dd>{ratio(hub.mean_hub_dep_late_rate)}</dd>
        </div>
      </dl>
      <a className="hub-link" href={`#/?hub=${encodeURIComponent(hub.hub)}`} aria-label={`Voir les correspondances de ${hub.hub}`}>
        Voir les correspondances
      </a>
    </li>
  )
}

export function HubsView() {
  const [page, setPage] = useState<HubPage | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [shown, setShown] = useState(PAGE)

  useEffect(() => {
    const controller = new AbortController()
    getHubs(controller.signal)
      .then((data) => {
        setPage(data)
        setStatus('ready')
      })
      .catch(() => !controller.signal.aborted && setStatus('error'))
    return () => controller.abort()
  }, [])

  return (
    <main className="content">
      <div className="top">
        <div>
          <h1>Aéroports</h1>
          <p>
            Triés par part estimée de correspondances en risque élevé.
            {page?.window_start && page.window_end ? ` ${decisionWindow(page.window_start, page.window_end)}.` : ''}
          </p>
        </div>
      </div>
      {status === 'loading' && <p className="empty" role="status">Chargement des aéroports…</p>}
      {status === 'error' && <p className="empty">Donnée indisponible : l'API de lecture ne répond pas.</p>}
      {status === 'ready' && page && page.hubs.length === 0 && <p className="empty">Aucune correspondance évaluée pour l'instant.</p>}
      {status === 'ready' && page && page.hubs.length > 0 && (
        <>
          <p className="note">
            Part et niveaux sont des estimations du modèle, pas des retards constatés. Retards et départs en retard sur 30 jours : valeurs connues à l'instant de décision, moyennées sur les correspondances évaluées. Une petite taille d'échantillon rend la part peu fiable.
            {page.alerts_source === 'scores' ? ' Alertes : comptées depuis les scores (table des alertes absente).' : ' Alertes : lues dans la table des alertes du rejeu.'}
            {' '}Une alerte est émise pour chaque correspondance dont la probabilité estimée atteint le seuil : le nombre d'alertes égale donc celui du risque élevé.
          </p>
          <ul className="hubs">
            {page.hubs.slice(0, shown).map((hub, index) => (
              <Row key={hub.hub} hub={hub} index={index} />
            ))}
          </ul>
          {shown < page.hubs.length && (
            <button type="button" className="more" onClick={() => setShown((n) => n + PAGE)}>
              Afficher {Math.min(PAGE, page.hubs.length - shown)} de plus
            </button>
          )}
        </>
      )}
    </main>
  )
}
