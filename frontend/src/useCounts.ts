import { useEffect, useState } from 'react'
import { getConnections, type Level } from './api'
import { LEVELS } from './levels'

// Totaux par niveau pour le contrôle segmenté, même quand un seul groupe est affiché.
export function useCounts(hub: string, enabled: boolean, asOf?: string): Partial<Record<Level, number>> {
  const [counts, setCounts] = useState<Partial<Record<Level, number>>>({})
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    setCounts({})
    for (const level of LEVELS)
      getConnections({ level, hub: hub || undefined, limit: 1, asOf }, controller.signal)
        .then((page) => setCounts((c) => ({ ...c, [level]: page.total })))
        .catch(() => undefined)
    return () => controller.abort()
  }, [hub, enabled, asOf])
  return counts
}
