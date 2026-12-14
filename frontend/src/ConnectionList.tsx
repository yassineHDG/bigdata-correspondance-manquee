import type { Connection, Level } from './api'
import { connectionRoute, flightName, minutes, percent } from './format'
import { LEVEL_LABEL, LevelIcon } from './levels'
import type { Group } from './useGroup'

export type Sort = 'score' | 'margin' | 'departure'

export const SORTS: { value: Sort; label: string }[] = [
  { value: 'score', label: 'Probabilité ↓' },
  { value: 'margin', label: 'Marge ↑' },
  { value: 'departure', label: 'Départ' },
]

// L'API renvoie l'ordre par probabilité décroissante. Les autres tris portent sur les lignes déjà chargées.
function sorted(items: Connection[], sort: Sort): Connection[] {
  if (sort === 'score') return items
  const key = (c: Connection) =>
    sort === 'margin' ? (c.layover_margin_min ?? Infinity) : c.out_flight?.scheduled_departure ? Date.parse(c.out_flight.scheduled_departure) : Infinity
  return [...items].sort((a, b) => key(a) - key(b))
}

interface Props {
  level: Level
  group: Group
  proposed: ReadonlySet<string>
  sort?: Sort
  onSelect: (c: Connection, from?: DOMRect) => void
}

export function ConnectionGroup({ level, group, proposed, sort = 'score', onSelect }: Props) {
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
          <ul className="rows">
            {sorted(group.items, sort).map((c) => (
              <li key={c.connection_id}>
                <button
                  type="button"
                  className="row"
                  data-level={c.level}
                  aria-haspopup="dialog"
                  onClick={(event) => onSelect(c, event.currentTarget.getBoundingClientRect())}
                >
                  <span className="cell leg">
                    <strong>{connectionRoute(c)}</strong>
                    <span className="sub">
                      {flightName(c.in_flight)} puis {flightName(c.out_flight)}
                    </span>
                  </span>
                  <span className="cell">
                    <strong>{minutes(c.layover_margin_min)}</strong>
                    <span className="sub">Marge estimée à {c.hub}</span>
                  </span>
                  <span className="cell score">
                    <strong>{percent(c.score)}</strong>
                    <span className="sub">Probabilité estimée</span>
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
