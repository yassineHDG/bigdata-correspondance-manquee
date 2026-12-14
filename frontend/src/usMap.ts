import { geoAlbersUsa, geoPath } from 'd3-geo'
import { feature, mesh } from 'topojson-client'
import atlas from 'us-atlas/states-albers-10m.json'
import { AIRPORTS } from './airports'

type Topo = Parameters<typeof feature>[0]
const topology = atlas as unknown as Topo & { objects: Record<string, never> }

// Fond de carte commun : contours des États-Unis déjà projetés (Albers, 975 x 610), calculés une seule fois.
const toPath = geoPath()
export const nation = toPath(feature(topology, topology.objects.nation) as never) ?? ''
export const borders = toPath(mesh(topology, topology.objects.states, (a, b) => a !== b) as never) ?? ''
const projection = geoAlbersUsa().scale(1300).translate([487.5, 305])

export const W = 975
export const H = 610

export type Point = readonly [number, number]

export function project(code: string | null | undefined): Point | null {
  const airport = code ? AIRPORTS[code] : undefined
  return airport ? (projection([airport[0], airport[1]]) as Point | null) : null
}

export const cityOf = (code: string | null | undefined) => (code && AIRPORTS[code] ? AIRPORTS[code][2] : '')

function control(a: Point, b: Point): Point {
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]]
  const length = Math.hypot(dx, dy) || 1
  const bend = Math.min(0.22 * length, 90)
  return [(a[0] + b[0]) / 2 + (-dy / length) * bend, (a[1] + b[1]) / 2 + (dx / length) * bend]
}

// Longueur approchée de l'arc, pour répartir le temps de vol entre les deux étapes.
export function arcLength(a: Point, b: Point): number {
  const [cx, cy] = control(a, b)
  let [length, px, py] = [0, a[0], a[1]]
  for (let i = 1; i <= 24; i++) {
    const t = i / 24
    const x = (1 - t) ** 2 * a[0] + 2 * (1 - t) * t * cx + t * t * b[0]
    const y = (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * cy + t * t * b[1]
    length += Math.hypot(x - px, y - py)
    ;[px, py] = [x, y]
  }
  return length
}

// Arc doux entre deux points : le trajet se lit comme un vol, pas comme une droite.
export function arc(a: Point, b: Point): string {
  const [cx, cy] = control(a, b)
  return `M${a[0].toFixed(1)} ${a[1].toFixed(1)}Q${cx.toFixed(1)} ${cy.toFixed(1)} ${b[0].toFixed(1)} ${b[1].toFixed(1)}`
}
