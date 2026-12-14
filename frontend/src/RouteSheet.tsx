import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import type { Connection } from './api'
import { connectionRoute } from './format'
import { cityOf } from './usMap'
import { LevelBadge } from './levels'
import { RouteMap } from './RouteMap'
import { ScorePanel } from './ScorePanel'

interface Props {
  connection: Connection | null
  proposed: boolean
  onPropose: (id: string) => void
  onWithdraw: (id: string) => void
  onClose: () => void
}

const CLOSE_MS = 150 // --modal-close-dur de transitions.dev : fermer est plus rapide qu'ouvrir.

// Fenêtre de la correspondance : la carte du trajet à gauche, les chiffres à droite.
// Ouverture : mise à l'échelle depuis 0,96 avec fondu (modal transitions.dev). Échap, croix ou fond ferment.
export function RouteSheet({ connection, proposed, onPropose, onWithdraw, onClose }: Props) {
  const [shown, setShown] = useState<Connection | null>(connection)
  const [phase, setPhase] = useState<'closed' | 'open' | 'closing'>('closed')
  const dialog = useRef<HTMLDivElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const returnTo = useRef<HTMLElement | null>(null)

  useEffect(() => {
    if (connection) {
      returnTo.current = document.activeElement as HTMLElement | null
      setShown(connection)
      const frame = requestAnimationFrame(() => requestAnimationFrame(() => setPhase('open')))
      return () => cancelAnimationFrame(frame)
    }
    setPhase((current) => (current === 'open' ? 'closing' : current))
    const timer = setTimeout(() => {
      setShown(null)
      setPhase('closed')
      returnTo.current?.focus?.()
    }, CLOSE_MS)
    return () => clearTimeout(timer)
  }, [connection])

  useEffect(() => {
    if (phase === 'open') closeButton.current?.focus()
  }, [phase])

  useEffect(() => {
    if (!shown) return
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previous
    }
  }, [shown])

  // Échap ferme depuis n'importe où, même avant que le focus soit entré dans la fenêtre.
  useEffect(() => {
    if (!connection) return
    const onEscape = (event: globalThis.KeyboardEvent) => event.key === 'Escape' && onClose()
    document.addEventListener('keydown', onEscape)
    return () => document.removeEventListener('keydown', onEscape)
  }, [connection, onClose])

  if (!shown) return null

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== 'Tab' || !dialog.current) return
    const focusable = dialog.current.querySelectorAll<HTMLElement>('a[href], button:not([disabled])')
    if (focusable.length === 0) return
    const [first, last] = [focusable[0], focusable[focusable.length - 1]]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  return (
    <div className={`sheet-layer${phase === 'open' ? ' is-open' : phase === 'closing' ? ' is-closing' : ''}`}>
      <div className="scrim" onClick={onClose} aria-hidden="true" />
      <div ref={dialog} className="sheet" role="dialog" aria-modal="true" aria-label={`Correspondance ${connectionRoute(shown)}`} onKeyDown={onKeyDown}>
        <button ref={closeButton} type="button" className="sheet-close" aria-label="Fermer" onClick={onClose}>
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
            <path d="M3 3l10 10M13 3 3 13" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
        </button>
        <div className="sheet-map">
          <RouteMap connection={shown} />
          <div className="map-caption">
            <strong>{connectionRoute(shown)}</strong>
            <LevelBadge level={shown.level} />
          </div>
          <ol className="stops" aria-label="Étapes du trajet">
            {[
              ['Départ', shown.in_flight?.origin],
              ['Escale', shown.hub],
              ['Arrivée', shown.out_flight?.dest],
            ].map(([role, code]) => (
              <li key={role}>
                <span className="sub">{role}</span>
                <strong>{code}</strong>
                <span className="sub">{cityOf(code)}</span>
              </li>
            ))}
          </ol>
          <p className="map-key">Le trait suit le niveau de risque estimé : vert faible, jaune moyen, rouge élevé.</p>
        </div>
        <ScorePanel connection={shown} proposed={proposed} onPropose={onPropose} onWithdraw={onWithdraw} />
      </div>
    </div>
  )
}
