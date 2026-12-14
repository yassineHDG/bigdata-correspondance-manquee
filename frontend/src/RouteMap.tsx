import { geoAlbersUsa, geoPath } from 'd3-geo'
import { useEffect, useId, useMemo, useState } from 'react'
import { feature, mesh } from 'topojson-client'
import atlas from 'us-atlas/states-albers-10m.json'
import { AIRPORTS } from './airports'
import type { Connection } from './api'
import { LEVEL_LABEL } from './levels'

type Topo = Parameters<typeof feature>[0]
const topology = atlas as unknown as Topo & { objects: Record<string, never> }

// Fond de carte : contours des États-Unis déjà projetés (Albers, 975 x 610), calculés une seule fois.
const toPath = geoPath()
const nation = toPath(feature(topology, topology.objects.nation) as never) ?? ''
const borders = toPath(mesh(topology, topology.objects.states, (a, b) => a !== b) as never) ?? ''
const projection = geoAlbersUsa().scale(1300).translate([487.5, 305])

const W = 975
const H = 610

type Point = readonly [number, number]

function project(code: string | null | undefined): Point | null {
  const airport = code ? AIRPORTS[code] : undefined
  return airport ? (projection([airport[0], airport[1]]) as Point | null) : null
}

// Arc doux entre deux points : le trajet se lit comme un vol, pas comme une droite.
function arc(a: Point, b: Point): string {
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]]
  const length = Math.hypot(dx, dy) || 1
  const bend = Math.min(0.22 * length, 90)
  const cx = (a[0] + b[0]) / 2 + (-dy / length) * bend
  const cy = (a[1] + b[1]) / 2 + (dx / length) * bend
  return `M${a[0].toFixed(1)} ${a[1].toFixed(1)}Q${cx.toFixed(1)} ${cy.toFixed(1)} ${b[0].toFixed(1)} ${b[1].toFixed(1)}`
}

function fit(points: Point[]) {
  const xs = points.map((p) => p[0])
  const ys = points.map((p) => p[1])
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const pad = 110
  const k = Math.max(1, Math.min(4, W / (maxX - minX + 2 * pad), H / (maxY - minY + 2 * pad)))
  return { k, cx: (minX + maxX) / 2, cy: (minY + maxY) / 2 }
}

// Carte du trajet : origine, aéroport de correspondance, destination. Pointillés dessinés puis zoom doux.
// La couleur suit le niveau de risque (faible : vert, moyen : jaune, élevé : rouge) ; le niveau reste aussi écrit.
export function RouteMap({ connection }: { connection: Connection }) {
  const id = useId()
  const codes = [connection.in_flight?.origin, connection.hub, connection.out_flight?.dest]
  const points = codes.map(project)
  const complete = points.every((p): p is Point => p !== null)
  const [zoomed, setZoomed] = useState(false)

  useEffect(() => {
    setZoomed(false)
    const frame = requestAnimationFrame(() => requestAnimationFrame(() => setZoomed(true)))
    return () => cancelAnimationFrame(frame)
  }, [connection.connection_id])

  const view = useMemo(() => (complete ? fit(points as Point[]) : { k: 1, cx: W / 2, cy: H / 2 }), [complete, ...points.flat()]) // eslint-disable-line react-hooks/exhaustive-deps
  const k = zoomed ? view.k : 1
  const transform = zoomed
    ? `translate(${W / 2}px, ${H / 2}px) scale(${view.k}) translate(${-view.cx}px, ${-view.cy}px)`
    : `translate(0px, 0px) scale(1) translate(0px, 0px)`
  const label = `Carte du trajet ${codes.filter(Boolean).join(', ')}, ${LEVEL_LABEL[connection.level].toLowerCase()}`

  return (
    <figure className="map" data-level={connection.level}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} preserveAspectRatio="xMidYMid slice">
        <g className="map-world" style={{ transform }}>
          <path className="map-land" d={nation} />
          <path className="map-borders" d={borders} vectorEffect="non-scaling-stroke" />
          {complete && (
            <>
              {[0, 1].map((leg) => {
                const [a, b] = [points[leg] as Point, points[leg + 1] as Point]
                const d = arc(a, b)
                return (
                  <g key={leg}>
                    <mask id={`${id}-m${leg}`} maskUnits="userSpaceOnUse" x="0" y="0" width={W} height={H}>
                      <path className="map-reveal" d={d} pathLength={1} style={{ animationDelay: `${leg * 380 + 220}ms`, strokeWidth: 16 / k }} />
                    </mask>
                    <path className="map-route" d={d} mask={`url(#${id}-m${leg})`} vectorEffect="non-scaling-stroke" />
                  </g>
                )
              })}
              {(points as Point[]).map((p, i) => (
                <g key={i} className={i === 1 ? 'map-stop map-hub' : 'map-stop'} style={{ animationDelay: `${i * 190 + 160}ms` }}>
                  <circle cx={p[0]} cy={p[1]} r={(i === 1 ? 7 : 5.5) / k} strokeWidth={2.5 / k} />
                  <text x={p[0]} y={p[1] - 13 / k} fontSize={13 / k} strokeWidth={4 / k} textAnchor="middle">
                    {codes[i]}
                  </text>
                </g>
              ))}
            </>
          )}
        </g>
      </svg>
      {!complete && <figcaption className="map-note">Carte indisponible : coordonnées d'un aéroport manquantes.</figcaption>}
    </figure>
  )
}
