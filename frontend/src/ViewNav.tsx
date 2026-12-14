const VIEWS = [
  { key: 'connections', label: 'Correspondances', href: '#/' },
  { key: 'airports', label: 'Aéroports', href: '#/aeroports' },
] as const

export function ViewNav({ current }: { current: (typeof VIEWS)[number]['key'] }) {
  return (
    <nav className="views" aria-label="Vues">
      {VIEWS.map((view) => (
        <a key={view.key} href={view.href} aria-current={view.key === current ? 'page' : undefined}>
          {view.label}
        </a>
      ))}
    </nav>
  )
}
