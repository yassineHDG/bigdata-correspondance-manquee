const VIEWS = [
  { key: 'connections', label: 'Correspondances', href: '#/' },
  { key: 'airports', label: 'Aéroports', href: '#/aeroports' },
] as const

// Le nœud reste monté d'une vue à l'autre : l'indicateur glisse au lieu de sauter.
export function ViewNav({ current }: { current: (typeof VIEWS)[number]['key'] }) {
  const index = VIEWS.findIndex((view) => view.key === current)
  return (
    <nav className="views" aria-label="Vues">
      {VIEWS.map((view) => (
        <a key={view.key} href={view.href} aria-current={view.key === current ? 'page' : undefined}>
          {view.label}
        </a>
      ))}
      <span className="views-ink" aria-hidden="true" style={{ transform: `translateX(${index * 100}%)` }} />
    </nav>
  )
}
