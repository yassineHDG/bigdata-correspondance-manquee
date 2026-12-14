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
            {(points as Point[]).map((p, i) => {
              // Les étiquettes vont de côté, vers l'extérieur du trajet, pour ne jamais se chevaucher.
              const [first, last] = [points[0] as Point, points[2] as Point]
              // Départ et arrivée vont du côté opposé à l'autre extrémité ; l'escale va du côté opposé au départ.
              const left = i === 0 ? first[0] <= last[0] : i === 2 ? last[0] < first[0] : p[0] > first[0]
              const x = p[0] + (left ? -22 : 22)
              const anchor = left ? 'end' : 'start'
              return (
                <g key={i} className={i === 1 ? 'map-stop map-hub' : 'map-stop'} style={{ animationDelay: `${i * 320 + 200}ms` }}>
                  <circle cx={p[0]} cy={p[1]} r={i === 1 ? 12 : 9} />
                  <text className="map-role" x={x} y={p[1] - 26} textAnchor={anchor}>
                    {roles[i]}
                  </text>
                  <text className="map-code" x={x} y={p[1] + 8} textAnchor={anchor}>
                    {codes[i]}
                  </text>
                  <text className="map-city" x={x} y={p[1] + 34} textAnchor={anchor}>
                    {cityOf(codes[i])}
                  </text>
                </g>
              )
            })}
          </>
        )}
      </svg>
      {!complete && <figcaption className="map-note">Carte indisponible : coordonnées d'un aéroport manquantes.</figcaption>}
    </figure>
  )
}
