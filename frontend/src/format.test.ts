import { describe, expect, it } from 'vitest'
import { decisionWindow, duration, gap } from './format'

describe('formats', () => {
  it('écrit les durées en heures et jours, minutes brutes au-delà d’un jour', () => {
    expect(duration(45)).toBe('45\u00a0min')
    expect(duration(567)).toBe('9\u00a0h\u00a027')
    expect(duration(3741)).toContain('2\u00a0j 14\u00a0h')
    expect(duration(3741)).toContain('3\u202f741')
    expect(duration(null)).toBe('donnée indisponible')
  })

  it('compare deux horaires prévus', () => {
    expect(gap('2024-07-01T14:00:00Z', '2024-07-01T16:15:00Z')).toBe('2\u00a0h\u00a015 plus tard')
    expect(gap('2024-07-01T14:00:00Z', '2024-07-01T13:20:00Z', 'après', 'avant')).toBe('40\u00a0min avant')
    expect(gap(null, '2024-07-01T13:20:00Z')).toBe('donnée indisponible')
  })

  it('libelle la fenêtre de décision', () => {
    expect(decisionWindow('2024-07-01T12:00:00Z', '2024-07-01T12:03:00Z')).toMatch(/12:00 à 12:03 UTC, le 1 juillet 2024/)
  })
})
