import { useEffect, useState } from 'react'
import { getImportance, getValidation, type Connection, type HubSummary, type Importance, type Level, type Meta, type Validation } from './api'
import { LEVEL_LABEL, LEVELS, LevelIcon } from './levels'
import { connectionRoute, percent, ratio, value } from './format'
import { cityOf } from './usMap'

export type Filter = 'all' | Level
const n = (v: number) => v.toLocaleString('fr-FR')
const pct2 = (v: number) => `${(v * 100).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} %`

export function useValidation(): Validation | null {
  const [validation, setValidation] = useState<Validation | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getValidation(controller.signal).then(setValidation).catch(() => undefined)
    return () => controller.abort()
  }, [])
  return validation
}

function Arrow() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" focusable="false">
      <path d="M4 10 10 4M5 4h5v5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

interface KpiProps {
  counts: Partial<Record<Level, number>>
  filter: Filter
  onFilter: (filter: Filter) => void
}

// Quatre chiffres qui servent aussi de filtres : un clic filtre la liste sur ce niveau.
export function Kpis({ counts, filter, onFilter }: KpiProps) {
  const known = LEVELS.every((level) => counts[level] !== undefined)
  const total = LEVELS.reduce((sum, level) => sum + (counts[level] ?? 0), 0)
  const cards: { key: Filter; label: string; figure: number | null; note: string }[] = [
    { key: 'all', label: 'Correspondances', figure: known ? total : null, note: 'évaluées à cet instant du rejeu' },
    ...LEVELS.map((level) => ({
      key: level as Filter,
      label: LEVEL_LABEL[level],
      figure: counts[level] ?? null,
      note: known && total > 0 ? `${ratio((counts[level] ?? 0) / total)} du total (estimé)` : '',
    })),
  ]
  return (
    <ul className="kpis" aria-label="Chiffres clés de la sélection">
      {cards.map((card, index) => (
        <li key={card.key} style={{ '--i': index } as React.CSSProperties}>
          <button type="button" className={`kpi kpi-${card.key}`} aria-pressed={filter === card.key} onClick={() => onFilter(card.key)}>
            <span className="kpi-top">
              <span className="kpi-label">
                {card.key !== 'all' && <LevelIcon level={card.key} />}
                {card.label}
              </span>
              <span className="kpi-go">
                <Arrow />
              </span>
            </span>
            <span className="kpi-figure">{card.figure === null ? '…' : n(card.figure)}</span>
            <span className="kpi-note">{card.note}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

// Le rejeu en une ligne de temps : un repère par minute de décision, la minute choisie est marquée.
export function TimelineCard({ meta, clock, setClock }: { meta: Meta | null; clock: string | null; setClock: (iso: string) => void }) {
  if (!meta?.decision_time_min || !meta.decision_time_max) return null
  const [min, max] = [Date.parse(meta.decision_time_min), Date.parse(meta.decision_time_max)]
  const now = clock ? Date.parse(clock) : max
  const ticks: number[] = []
  for (let t = min; t <= max; t += 60_000) ticks.push(t)
  const hm = (t: number) => new Date(t).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })
  const position = max === min ? 100 : ((now - min) / (max - min)) * 100
  return (
    <section className="card card-timeline" aria-labelledby="timeline-title">
      <h2 id="timeline-title">Horloge du rejeu</h2>
      <p className="card-sub">Choisir une minute pour revoir les décisions connues à cet instant.</p>
      <div className="track" style={{ '--at': `${position}%` } as React.CSSProperties}>
        <span className="track-fill" />
        <span className="track-pin">{hm(now)}</span>
        <ol>
          {ticks.map((t) => (
            <li key={t}>
              <button type="button" aria-pressed={t === now} onClick={() => setClock(new Date(t).toISOString())}>
                {hm(t)}
              </button>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

// Les plus exposées : les cinq plus fortes probabilités, un clic ouvre le trajet.
export function ExposedCard({ items, onSelect }: { items: Connection[]; onSelect: (c: Connection, from?: DOMRect) => void }) {
  return (
    <section className="card card-exposed" aria-labelledby="exposed-title">
      <h2 id="exposed-title">Les plus exposées</h2>
      <p className="card-sub">Probabilité estimée la plus haute à cet instant.</p>
      {items.length === 0 && <p className="card-sub">Aucune correspondance à ce niveau.</p>}
      <ul>
        {items.slice(0, 5).map((c) => (
          <li key={c.connection_id}>
            <button type="button" onClick={(event) => onSelect(c, event.currentTarget.getBoundingClientRect())}>
              <span className="exposed-icon" data-level={c.level}>
                <LevelIcon level={c.level} />
              </span>
              <span className="exposed-text">
                <strong>{connectionRoute(c)}</strong>
                <span>Marge estimée {c.layover_margin_min === null ? 'indisponible' : `${Math.round(c.layover_margin_min)} min`}</span>
              </span>
              <strong className="exposed-score">{percent(c.score)}</strong>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

// Le modèle : seuil, précision et rappel de la validation. Carte sombre, comme l'en-tête.
export function ModelCard({ meta, validation }: { meta: Meta | null; validation: Validation | null }) {
  if (!meta || typeof meta.threshold !== 'number') return null
  const t = (v: number) => v.toLocaleString('fr-FR', { maximumFractionDigits: 3 })
  return (
    <section className="card card-model" aria-labelledby="model-title">
      <h2 id="model-title">Le modèle alerte dès {t(meta.threshold)}</h2>
      <p className="card-sub">Risque moyen de {t(meta.medium_min)} à moins de {t(meta.threshold)}, faible en dessous.</p>
      {validation && (
        <dl className="model-figures">
          <div>
            <dt>Précision</dt>
            <dd>{pct2(validation.precision)}</dd>
          </div>
          <div>
            <dt>Rappel</dt>
            <dd>{pct2(validation.recall)}</dd>
          </div>
        </dl>
      )}
      {validation && <p className="card-sub">Mesurés sur la {validation.period}, pas sur le test.</p>}
    </section>
  )
}

export function ImportanceCard() {
  const [data, setData] = useState<Importance | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getImportance(controller.signal).then(setData).catch(() => undefined)
    return () => controller.abort()
  }, [])
  return (
    <section className="card card-importance" aria-labelledby="importance-title">
      <h2 id="importance-title">Ce que pèse le modèle</h2>
      <p className="card-sub">Importance globale par famille de variables. Elle n'explique pas une prédiction.</p>
      {data && Array.isArray(data.families) ? (
        <ul>
          {data.families.map((family) => (
            <li key={family.key}>
              <span>{family.label}</span>
              <span className="bar" aria-hidden="true">
                <span style={{ transform: `scaleX(${family.share})` }} />
              </span>
              <strong>{ratio(family.share)}</strong>
            </li>
          ))}
        </ul>
      ) : (
        <p className="card-sub">Chargement…</p>
      )}
    </section>
  )
}

// Fiche de l'aéroport sélectionné sur la carte, ou du réseau entier. Tout vient de /hubs.
export function HubCard({ hubs, hub }: { hubs: HubSummary[]; hub: string }) {
  const one = hubs.find((h) => h.hub === hub)
  if (hubs.length === 0) return null
  const scored = hubs.reduce((sum, h) => sum + h.scored, 0)
  const high = hubs.reduce((sum, h) => sum + h.high, 0)
  const alerts = hubs.reduce((sum, h) => sum + h.alerts, 0)
  const stats: [string, string][] = one
    ? [
        ['Correspondances évaluées', n(one.scored)],
        ['Part en risque élevé (estimée)', ratio(one.high_rate)],
        ['Retard moyen des routes, 30 jours', value(one.mean_route_arr_delay_min, 'min')],
        ['Départs en retard, 30 jours', ratio(one.mean_hub_dep_late_rate)],
      ]
    : [
        ['Correspondances évaluées', n(scored)],
        ['Part en risque élevé (estimée)', ratio(scored ? high / scored : null)],
        ['Alertes émises', n(alerts)],
        ['Aéroports', n(hubs.length)],
      ]
  return (
    <section className="card card-hub" aria-label="Résumé de l'aéroport">
      <h2>{one ? `${one.hub} — ${cityOf(one.hub)}` : 'Tous les aéroports'}</h2>
      <dl>
        {stats.map(([label, figure]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{figure}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
