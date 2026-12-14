import { useEffect, useState } from 'react'
import { getHubs, type HubSummary } from './api'
import { borders, H, nation, project, W } from './usMap'

// Carte d'ouverture : les aéroports de correspondance, taille proportionnelle au nombre de correspondances évaluées.
// Un clic filtre la liste sur l'aéroport. Rien n'est coloré ici : la couleur est réservée aux niveaux de risque.
export function HubMap({ hub }: { hub: string }) {
  const [hubs, setHubs] = useState<HubSummary[]>([])

  useEffect(() => {
    const controller = new AbortController()
    getHubs(controller.signal)
      .then((page) => setHubs(page.hubs))
      .catch(() => undefined)
    return () => controller.abort()
  }, [])

  const max = Math.max(1, ...hubs.map((h) => h.scored))

  return (
    <figure className="hubmap">
      <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label="Carte des hubs de correspondance">
        <path className="map-land" d={nation} />
        <path className="map-borders" d={borders} />
        {hubs.map((h, index) => {
          const p = project(h.hub)
          if (!p) return null
          const r = 9 + Math.sqrt(h.scored / max) * 22
          const active = hub === h.hub
          return (
            <a
              key={h.hub}
              href={`#/?hub=${encodeURIComponent(h.hub)}`}
              className={active ? 'hubdot is-active' : 'hubdot'}
              aria-label={`${h.hub}, ${h.scored.toLocaleString('fr-FR')} correspondances, voir la liste`}
              style={{ animationDelay: `${index * 50 + 200}ms` }}
            >
              <circle className="hubdot-halo" cx={p[0]} cy={p[1]} r={r + 8} />
              <circle className="hubdot-core" cx={p[0]} cy={p[1]} r={r} />
              <text x={p[0]} y={p[1] + r + 22} textAnchor="middle" className="hubdot-code">
                {h.hub}
              </text>
            </a>
          )
        })}
      </svg>
      <figcaption className="legend">
        <span className="legend-size" aria-hidden="true">
          <i style={{ width: 10, height: 10 }} />
          <i style={{ width: 18, height: 18 }} />
          <i style={{ width: 28, height: 28 }} />
        </span>
        <span>La taille du point suit le nombre de correspondances évaluées à l'aéroport.</span>
        <span className="legend-pick">
          <i aria-hidden="true" />
          Aéroport sélectionné
        </span>
      </figcaption>
    </figure>
  )
}
