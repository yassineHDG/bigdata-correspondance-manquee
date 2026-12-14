import type { Connection, Level } from './api'
import { flightName, flightRoute, minutes, percent } from './format'
import { LEVEL_LABEL, LevelIcon } from './levels'
import type { CSSProperties } from 'react'
import type { Group } from './useGroup'

interface Props {
  level: Level
  group: Group
  selectedId: string | null
  proposed: ReadonlySet<string>
  onSelect: (c: Connection) => void
}

export function ConnectionGroup({ level, group, selectedId, proposed, onSelect }: Props) {
  const headingId = `group-${level}`
  return (
    <section className="group" aria-labelledby={headingId} data-level-group={level}>
      <div className="group-head">
        <h2 id={headingId} className={`group-name level level-${level}`}>
          <LevelIcon level={level} />
          {LEVEL_LABEL[level]}
        </h2>
        {group.status === 'ready' && <span className="count">{group.total.toLocaleString('fr-FR')} correspondances</span>}
      </div>
      {group.status === 'loading' && (
        <div className="skeleton" role="status" aria-label="Chargement des correspondances">
          {[0, 1, 2].map((i) => (
            <span key={i} className="skeleton-row" />
          ))}
        </div>
      )}
      {group.status === 'error' && <p className="empty">Donnée indisponible : l'API de lecture ne répond pas.</p>}
      {group.status === 'ready' && group.items.length === 0 && <p className="empty">Aucune correspondance à ce niveau pour cette sélection.</p>}
      {group.status === 'ready' && group.items.length > 0 && (
        <>
          <div className="columns" aria-hidden="true">
            <span>Vol entrant</span>
            <span>Vol sortant</span>
            <span>Marge estimée</span>
            <span>Probabilité estimée</span>
          </div>
          <ul className="rows">
            {group.items.map((c, index) => (
              <li key={c.connection_id} style={{ '--i': Math.min(index, 8) } as CSSProperties}>
                <button
                  type="button"
                  className="row"
                  data-level={c.level}
                  aria-pressed={c.connection_id === selectedId}
                  onClick={() => onSelect(c)}
                >
                  <span className="cell leg">
                    <strong>{flightRoute(c.in_flight)}</strong>
                    <span className="sub">{flightName(c.in_flight)}</span>
                  </span>
                  <span className="cell leg">
                    <strong>{flightRoute(c.out_flight)}</strong>
                    <span className="sub">{flightName(c.out_flight)}</span>
                  </span>
                  <span className="cell">
                    <strong>{minutes(c.layover_margin_min)}</strong>
                    <span className="sub">{c.hub}</span>
                  </span>
                  <span className="cell score">
                    <strong>{percent(c.score)}</strong>
                    <span className="gauge" aria-hidden="true">
                      <span style={{ transform: `scaleX(${c.score})` }} />
                    </span>
                    <span className="sr-only">{LEVEL_LABEL[c.level]}</span>
                    {proposed.has(c.connection_id) && <span className="sub">Proposée à l'opérateur</span>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {group.cursor && (
            <button type="button" className="more" onClick={group.more} disabled={group.loadingMore}>
              {group.loadingMore ? 'Chargement…' : `Afficher ${group.total - group.items.length > 7 ? 7 : group.total - group.items.length} de plus`}
            </button>
          )}
        </>
      )}
    </section>
  )
}
