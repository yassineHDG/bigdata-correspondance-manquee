import { TabBar } from 'glisse'
import { useEffect, useMemo, useState } from 'react'
import { getMeta, type Connection, type Level, type Meta } from './api'
import { Banner } from './Banner'
import { ConnectionGroup } from './ConnectionList'
import { LEVELS, LEVEL_LABEL } from './levels'
import { ScorePanel } from './ScorePanel'
import { useGroup } from './useGroup'
import { utcTime } from './format'

type Filter = 'all' | Level

const TABS = [
  { value: 'all', label: 'Tous les niveaux' },
  ...LEVELS.map((level) => ({ value: level, label: LEVEL_LABEL[level] })),
]

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [hub, setHub] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [selected, setSelected] = useState<Connection | null>(null)
  const [proposed, setProposed] = useState<ReadonlySet<string>>(new Set())

  useEffect(() => {
    const controller = new AbortController()
    getMeta(controller.signal).then(setMeta).catch(() => undefined)
    return () => controller.abort()
  }, [])

  const high = useGroup('high', hub, filter === 'all' || filter === 'high')
  const medium = useGroup('medium', hub, filter === 'all' || filter === 'medium')
  const low = useGroup('low', hub, filter === 'all' || filter === 'low')
  const groups = { high, medium, low }
  const visible = LEVELS.filter((level) => filter === 'all' || filter === level)

  const current = useMemo(() => {
    const all = visible.flatMap((level) => groups[level].items)
    return all.find((c) => c.connection_id === selected?.connection_id) ?? all[0] ?? null
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, filter, high.items, medium.items, low.items])

  const asOf = [high, medium, low].find((g) => g.asOf)?.asOf ?? null

  return (
    <div className="app" data-glisse-backdrop>
      <header className="site">
        <Banner />
      </header>
      <main className="content">
      <div className="top">
        <div>
          <h1>Correspondances en danger</h1>
          <p>
            Triées par probabilité estimée de correspondance manquée.
            {asOf ? ` Horloge du rejeu : ${utcTime(asOf)}.` : ''}
          </p>
        </div>
        <label className="hub">
          <span>Aéroport</span>
          <select value={hub} onChange={(event) => setHub(event.target.value)}>
            <option value="">Tous les aéroports</option>
            {(meta?.hubs ?? []).map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </select>
        </label>
      </div>
      <nav className="tabs" aria-label="Niveau de risque">
        <TabBar className="level-tabs" items={TABS} value={filter} onValueChange={(value) => setFilter(value as Filter)} />
      </nav>
      <div className="layout">
        <div className="lists">
          {visible.map((level) => (
            <ConnectionGroup
              key={level}
              level={level}
              group={groups[level]}
              selectedId={current?.connection_id ?? null}
              proposed={proposed}
              onSelect={setSelected}
            />
          ))}
        </div>
        <ScorePanel
          connection={current}
          proposed={current ? proposed.has(current.connection_id) : false}
          onPropose={(id) => setProposed((s) => new Set(s).add(id))}
          onWithdraw={(id) =>
            setProposed((s) => {
              const next = new Set(s)
              next.delete(id)
              return next
            })
          }
        />
      </div>
      </main>
    </div>
  )
}
