import { useEffect } from 'react'
import type { Meta } from './api'
import { Banner } from './Banner'

const STEP_MS = 60_000
const TICK_MS = 1500

interface Props {
  meta: Meta | null
  clock: string | null
  setClock: (iso: string) => void
  playing: boolean
  setPlaying: (playing: boolean) => void
}

const hm = (iso: string) => new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })

// Barre de rejeu : la mention obligatoire de démonstration, l'horloge du rejeu et ses commandes.
// L'horloge avance de minute en minute entre la première et la dernière décision du rejeu.
export function ReplayBar({ meta, clock, setClock, playing, setPlaying }: Props) {
  const min = meta?.decision_time_min ? Date.parse(meta.decision_time_min) : null
  const max = meta?.decision_time_max ? Date.parse(meta.decision_time_max) : null
  const now = clock ? Date.parse(clock) : max
  const ready = min !== null && max !== null && now !== null

  const move = (delta: number) => {
    if (!ready) return
    setClock(new Date(Math.min(max, Math.max(min, now + delta))).toISOString())
  }

  useEffect(() => {
    if (!playing || !ready) return
    const timer = setInterval(() => {
      if (now >= max) return setPlaying(false)
      setClock(new Date(Math.min(max, now + STEP_MS)).toISOString())
    }, TICK_MS)
    return () => clearInterval(timer)
  }, [playing, ready, now, max, setClock, setPlaying])

  return (
    <div className="replay" role="region" aria-label="Mention de démonstration et horloge du rejeu">
      <Banner />
      {ready && (
        <div className="replay-controls" role="group" aria-label="Horloge du rejeu">
          <button type="button" onClick={() => move(-STEP_MS)} disabled={now <= min}>
            −1 min
          </button>
          <button
            type="button"
            className="replay-play"
            onClick={() => {
              if (now >= max) setClock(new Date(min).toISOString())
              setPlaying(!playing)
            }}
            aria-pressed={playing}
          >
            {playing ? 'Pause' : now >= max ? 'Rejouer' : 'Lecture'}
          </button>
          <button type="button" onClick={() => move(STEP_MS)} disabled={now >= max}>
            +1 min
          </button>
          <output className="replay-clock" aria-live="polite">
            {hm(new Date(now).toISOString())} UTC
          </output>
        </div>
      )}
    </div>
  )
}
