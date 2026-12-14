import { Button, Glass } from 'glisse'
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

// Glass est réservé à ce panneau et à la barre d'onglets. Le texte repose sur une couche pleine.
export function ScorePanel({ connection, proposed, onPropose, onWithdraw, detailLink = true }: Props) {
  return (
    <Glass className="panel-glass">
      <aside className="panel" aria-label="Correspondance sélectionnée" data-level={connection?.level}>
        {!connection ? (
          <p>Sélectionner une correspondance dans la liste.</p>
        ) : (
          <>
            <h2>
              {flightName(connection.in_flight)} puis {flightName(connection.out_flight)}
            </h2>
            <p className="big" data-testid="panel-score">
              {percent(connection.score)}
            </p>
            <p className="caption">probabilité estimée de correspondance manquée, calculée par le modèle</p>
            <LevelBadge level={connection.level} />
            <dl>
              <dt>Arrivée à {connection.hub}</dt>
              <dd>
                {flightName(connection.in_flight)}, {flightRoute(connection.in_flight)}, prévue {utcTime(connection.in_flight?.scheduled_arrival ?? null)}
              </dd>
              <dt>Départ de {connection.hub}</dt>
              <dd>
                {flightName(connection.out_flight)}, {flightRoute(connection.out_flight)}, prévu {utcTime(connection.out_flight?.scheduled_departure ?? null)}
              </dd>
              <dt>Marge estimée</dt>
              <dd>{minutes(connection.layover_margin_min)} au-delà du temps minimal de correspondance</dd>
            </dl>
            {detailLink && (
              <a className="detail-link" href={`#/connexion/${encodeURIComponent(connection.connection_id)}`}>
                Voir le détail
              </a>
            )}
            <div className="suggestion">
              <p>Le score est calculé. La suggestion reste à valider par un opérateur : aucune réservation n'est faite.</p>
              {proposed ? (
                <>
                  <p role="status">Proposée à l'opérateur, pour cette session seulement.</p>
                  <Button type="button" onClick={() => onWithdraw(connection.connection_id)}>
                    Retirer la proposition
                  </Button>
                </>
              ) : (
                <Button type="button" variant="filled" tint="var(--brand)" onClick={() => onPropose(connection.connection_id)}>
                  Proposer à l'opérateur
                </Button>
              )}
            </div>
          </>
        )}
      </aside>
    </Glass>
  )
}
