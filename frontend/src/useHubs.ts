import { useEffect, useState } from 'react'
import { getHubs, type HubSummary } from './api'

// Résumés par aéroport à l'instant du rejeu : alimentent la carte et la fiche de l'aéroport sélectionné.
export function useHubs(asOf: string | undefined): HubSummary[] {
  const [hubs, setHubs] = useState<HubSummary[]>([])
  useEffect(() => {
    const controller = new AbortController()
    getHubs(controller.signal, asOf)
      .then((page) => setHubs(page.hubs))
      .catch(() => undefined)
    return () => controller.abort()
  }, [asOf])
  return hubs
}
