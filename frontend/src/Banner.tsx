export const BANNER_TEXT = 'Démonstration - flux rejoué à partir de données historiques, passagers fictifs'

export function Banner() {
  return (
    <p className="banner" role="note">
      <span className="replay-dot" aria-hidden="true" />
      {BANNER_TEXT}
    </p>
  )
}
