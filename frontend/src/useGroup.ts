import { useCallback, useEffect, useRef, useState } from 'react'
import { getConnections, type Connection, type Level } from './api'

export const PAGE_SIZE = 7 // Miller : au plus 7 lignes visibles par groupe avant « Afficher plus »

export interface Group {
  status: 'loading' | 'ready' | 'error'
  items: Connection[]
  total: number
  cursor: string | null
  asOf: string | null
  more: () => void
  loadingMore: boolean
}

export function useGroup(level: Level, hub: string, enabled: boolean, asOf?: string): Group {
  const [state, setState] = useState<Omit<Group, 'more' | 'loadingMore'>>({ status: 'loading', items: [], total: 0, cursor: null, asOf: null })
  const [loadingMore, setLoadingMore] = useState(false)
  const cursor = useRef<string | null>(null)

  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    setState({ status: 'loading', items: [], total: 0, cursor: null, asOf: null })
    getConnections({ level, hub: hub || undefined, limit: PAGE_SIZE, asOf }, controller.signal)
      .then((page) => {
        cursor.current = page.next_cursor
        setState({ status: 'ready', items: page.items, total: page.total, cursor: page.next_cursor, asOf: page.as_of })
      })
      .catch((error) => {
        if (!controller.signal.aborted) setState((s) => ({ ...s, status: 'error' }))
        void error
      })
    return () => controller.abort()
  }, [level, hub, enabled, asOf])

  const more = useCallback(() => {
    if (!cursor.current) return
    setLoadingMore(true)
    getConnections({ level, hub: hub || undefined, limit: PAGE_SIZE, cursor: cursor.current, asOf })
      .then((page) => {
        cursor.current = page.next_cursor
        setState((s) => ({ ...s, items: [...s.items, ...page.items], cursor: page.next_cursor }))
      })
      .catch(() => setState((s) => ({ ...s, status: 'error' })))
      .finally(() => setLoadingMore(false))
  }, [level, hub, asOf])

  return { ...state, more, loadingMore }
}
