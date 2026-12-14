import { Button } from 'glisse'
import type { Connection } from './api'
import { flightName, flightRoute, minutes, percent, utcTime } from './format'
import { LevelBadge } from './levels'

interface Props {
  connection: Connection | null
  proposed: boolean
  onPropose: (id: string) => void
  onWithdraw: (id: string) => void
  detailLink?: boolean
}

// Le panneau des chiffres : probabilité, niveau, action, fenêtre de correspondance.
export function ScorePanel({ connection, proposed, onPropose, onWithdraw, detailLink = true }: Props) {
  return (
    <>
      <aside key={connection?.connection_id} className="panel" aria-label="Correspondance sélectionnée" data-level={connection?.level}>
        {!connection ? (
          <p>Sélectionner une correspondance dans la liste.</p>
        ) : (
          <>
            <h2>
              {flightName(connection.in_flight)} puis {flightName(connection.out_flight)}
            </h2>
            <div className="hero">
              <p className="big" data-testid="panel-score">
                {percent(connection.score)}
              </p>
              <span className="meter" aria-hidden="true">
                <span style={{ transform: `scaleX(${connection.score})` }} />
              </span>
            </div>
            <p className="caption">probabilité estimée de correspondance manquée, calculée par le modèle</p>
            <LevelBadge level={connection.level} />
            <div className="suggestion">
              <p>Le score est calculé. La suggestion reste à valider par un opérateur : aucune réservation n'est faite.</p>
              {proposed ? (
                <>
                  <p className="proposed" role="status">
                    <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
                      <path d="M3 8.5l3.2 3.2L13 4.8" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                    <span>
                      <strong>Proposée à l'opérateur</strong>
                      <span className="sub">En attente de validation. Visible pendant cette session seulement, rien n'est enregistré ni réservé.</span>
                    </span>
                  </p>
                  <Button type="button" onClick={() => onWithdraw(connection.connection_id)}>
                    Retirer la proposition
                  </Button>
                </>
              ) : (
                <Button type="button" variant="filled" tint="var(--btn)" onClick={() => onPropose(connection.connection_id)}>
                  Proposer à l'opérateur
                </Button>
              )}
            </div>
            <ol className="timeline" aria-label="Fenêtre de correspondance">
              <li className="node">
                <span className="term">Arrivée à {connection.hub}, prévue {utcTime(connection.in_flight?.scheduled_arrival ?? null)}</span>
                <span className="what">{flightName(connection.in_flight)}, {flightRoute(connection.in_flight)}</span>
              </li>
              <li className="buffer">
                <span className="buffer-badge">Marge estimée {minutes(connection.layover_margin_min)}</span>
              </li>
              <li className="node">
                <span className="term">Départ de {connection.hub}, prévu {utcTime(connection.out_flight?.scheduled_departure ?? null)}</span>
                <span className="what">{flightName(connection.out_flight)}, {flightRoute(connection.out_flight)}</span>
              </li>
            </ol>
            <p className="caption">La marge se compte au-delà du temps minimal de correspondance.</p>
            {detailLink && (
              <a className="detail-link" href={`#/connexion/${encodeURIComponent(connection.connection_id)}`}>
                Voir le détail
              </a>
            )}
          </>
        )}
      </aside>
    </>
  )
}
