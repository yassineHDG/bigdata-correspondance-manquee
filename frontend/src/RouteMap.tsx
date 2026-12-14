import { useId } from 'react'
import type { Connection } from './api'
import { LEVEL_LABEL } from './levels'
import { arc, borders, cityOf, H, nation, project, W, type Point } from './usMap'

// Carte complète des États-Unis avec le trajet : origine, escale (aéroport de correspondance), destination.
// Le fil en tirets se dessine de l'origine à la destination. Sa couleur suit le niveau de risque
// (faible : vert, moyen : jaune, élevé : rouge) ; le niveau reste aussi écrit à côté, avec une icône.
export function RouteMap({ connection }: { connection: Connection }) {
  const id = useId()
  const codes = [connection.in_flight?.origin, connection.hub, connection.out_flight?.dest]
  const points = codes.map(project)
  const complete = points.every((p): p is Point => p !== null)
  const label = `Carte du trajet ${codes.filter(Boolean).join(', ')}, ${LEVEL_LABEL[connection.level].toLowerCase()}`
  const roles = ['Départ', 'Escale', 'Arrivée']

  return (
    <figure className="map" data-level={connection.level}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        <path className="map-land" d={nation} />
        <path className="map-borders" d={borders} />
        {complete && (
          <>
            {[0, 1].map((leg) => {
              const d = arc(points[leg] as Point, points[leg + 1] as Point)
              return (
                <g key={leg}>
                  <mask id={`${id}-m${leg}`} maskUnits="userSpaceOnUse" x="0" y="0" width={W} height={H}>
                    <path className="map-reveal" d={d} pathLength={1} style={{ animationDelay: `${leg * 520 + 260}ms` }} />
                  </mask>
                  <path className="map-route" d={d} mask={`url(#${id}-m${leg})`} />
                </g>
              )
            })}
            {(points as Point[]).map((p, i) => (
              <g key={i} className={i === 1 ? 'map-stop map-hub' : 'map-stop'} style={{ animationDelay: `${i * 320 + 200}ms` }}>
                <circle cx={p[0]} cy={p[1]} r={i === 1 ? 11 : 8} />
                <text className="map-code" x={p[0]} y={p[1] - 22} textAnchor="middle">
                  {codes[i]}
                </text>
                <text className="map-city" x={p[0]} y={p[1] + 30} textAnchor="middle">
                  {i === 1 ? `${roles[i]} · ${cityOf(codes[i])}` : cityOf(codes[i])}
                </text>
              </g>
            ))}
          </>
        )}
      </svg>
      {!complete && <figcaption className="map-note">Carte indisponible : coordonnées d'un aéroport manquantes.</figcaption>}
    </figure>
  )
}
