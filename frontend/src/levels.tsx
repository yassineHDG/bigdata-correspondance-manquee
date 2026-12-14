import type { Level } from './api'

export const LEVELS: Level[] = ['high', 'medium', 'low']

// « Faible » ne veut jamais dire « sûr » : 36 % des correspondances ratées tombent en faible.
export const LEVEL_LABEL: Record<Level, string> = {
  high: 'Risque élevé',
  medium: 'Risque moyen',
  low: 'Risque faible',
}

// Une forme par niveau : le niveau n'est jamais porté par la couleur seule.
export function LevelIcon({ level }: { level: Level }) {
  const common = { width: 18, height: 18, viewBox: '0 0 18 18', 'aria-hidden': true, focusable: false } as const
  if (level === 'high')
    return (
      <svg {...common}>
        <path d="M9 2 17 16H1Z" fill="currentColor" />
        <path d="M9 7v4M9 13v.5" stroke="var(--surface)" strokeWidth="2" strokeLinecap="round" />
      </svg>
    )
  if (level === 'medium')
    return (
      <svg {...common}>
        <path d="M9 1.5 16.5 9 9 16.5 1.5 9Z" fill="currentColor" />
      </svg>
    )
  return (
    <svg {...common}>
      <circle cx="9" cy="9" r="6.5" fill="none" stroke="currentColor" strokeWidth="2" />
      <path d="M6 9h6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

export function LevelBadge({ level }: { level: Level }) {
  return (
    <span className={`level level-${level}`} data-level={level}>
      <LevelIcon level={level} />
      <span>{LEVEL_LABEL[level]}</span>
    </span>
  )
}
