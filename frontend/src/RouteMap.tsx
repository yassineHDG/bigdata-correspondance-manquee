import { useEffect, useId, useRef } from 'react'
import type { Connection } from './api'
import { LEVEL_LABEL } from './levels'
import { arc, arcLength, borders, cityOf, H, nation, project, W, type Point } from './usMap'

// Avion vu de dessus, nez vers le haut dans une grille 24 x 24.
export const PLANE_PATH = 'M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z'

// Carte complète des États-Unis avec le trajet : origine, escale (aéroport de correspondance), destination.
// Le fil en tirets se dessine de l'origine à la destination. Sa couleur suit le niveau de risque
// (faible : vert, moyen : jaune, élevé : rouge) ; le niveau reste aussi écrit à côté, avec une icône.
export function RouteMap({ connection, lead = 0 }: { connection: Connection; lead?: number }) {
  const id = useId()
  const svg = useRef<SVGSVGElement>(null)
  const plane = useRef<SVGGElement>(null)
  const codes = [connection.in_flight?.origin, connection.hub, connection.out_flight?.dest]
  const points = codes.map(project)
  const complete = points.every((p): p is Point => p !== null)
  const label = `Carte du trajet ${codes.filter(Boolean).join(', ')}, ${LEVEL_LABEL[connection.level].toLowerCase()}`
  const roles = ['Départ', 'Escale', 'Arrivée']

  // Temps de vol réparti selon la longueur de chaque étape : le trait et l'avion avancent ensemble.
  const [len0, len1] = complete ? [arcLength(points[0] as Point, points[1] as Point), arcLength(points[1] as Point, points[2] as Point)] : [1, 1]
  const flight = Math.min(3200, Math.max(1600, (len0 + len1) * 3.2))
  const legMs = [flight * (len0 / (len0 + len1)), flight * (len1 / (len0 + len1))]
  const legAt = [lead, lead + legMs[0]]
  const dAll = complete ? `${arc(points[0] as Point, points[1] as Point)}${arc(points[1] as Point, points[2] as Point).replace(/^M[^Q]*/, '')}` : ''

  useEffect(() => {
    const path = svg.current?.querySelector<SVGPathElement>('.plane-path')
    const mover = plane.current
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (!path || !mover || reduced || typeof path.getTotalLength !== 'function') return
    const total = path.getTotalLength()
    const start = performance.now() + lead
    let frame = 0
    const tick = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / flight))
      const at = total * t
      const p = path.getPointAtLength(at)
      const q = path.getPointAtLength(Math.min(total, at + 1))
      mover.setAttribute('transform', `translate(${p.x} ${p.y}) rotate(${(Math.atan2(q.y - p.y, q.x - p.x) * 180) / Math.PI})`)
      mover.style.opacity = now < start ? '0' : t < 1 ? '1' : '0'
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [lead, flight, dAll])

  return (
    <figure className="map" data-level={connection.level}>
      <svg ref={svg} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        <path className="map-land" d={nation} />
        <path className="map-borders" d={borders} />
        {complete && (
          <>
            {[0, 1].map((leg) => {
              const d = arc(points[leg] as Point, points[leg + 1] as Point)
              return (
                <g key={leg}>
                  <mask id={`${id}-m${leg}`} maskUnits="userSpaceOnUse" x="0" y="0" width={W} height={H}>
                    <path className="map-reveal" d={d} pathLength={1} style={{ animationDelay: `${legAt[leg]}ms`, animationDuration: `${legMs[leg]}ms`, animationTimingFunction: 'linear' }} />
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
                <g key={i} className={i === 1 ? 'map-stop map-hub' : 'map-stop'} style={{ animationDelay: `${i === 0 ? lead : i === 1 ? legAt[1] - 120 : lead + flight - 160}ms` }}>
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
            <path className="plane-path" d={dAll} fill="none" stroke="none" />
            <g ref={plane} className="plane" style={{ opacity: 0 }} aria-hidden="true">
              <g transform="scale(2.4) rotate(90) translate(-12 -12)">
                <path d={PLANE_PATH} />
              </g>
            </g>
          </>
        )}
      </svg>
      {!complete && <figcaption className="map-note">Carte indisponible : coordonnées d'un aéroport manquantes.</figcaption>}
    </figure>
  )
}
