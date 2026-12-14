import { TabBar } from 'glisse'
import { useEffect, useMemo, useState } from 'react'
import { getMeta, type Connection, type Level, type Meta } from './api'
import { Banner } from './Banner'
import { ConnectionGroup } from './ConnectionList'
import { LEVELS, LEVEL_LABEL } from './levels'
import { DetailView } from './DetailView'
import { ScorePanel } from './ScorePanel'
import { useGroup } from './useGroup'
import { utcTime } from './format'

type Filter = 'all' | Level

// Routage par ancre : #/connexion/<identifiant>. Le bouton Retour du navigateur fonctionne (loi de Jakob).
function useDetailId(): string | null {
  const read = () => {
    const match = /^#\/connexion\/(.+)$/.exec(window.location.hash)
    return match ? decodeURIComponent(match[1]) : null
  }
  const [id, setId] = useState(read)
  useEffect(() => {
    const onChange = () => setId(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return id
}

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

  const detailId = useDetailId()
  const listing = detailId === null
  const high = useGroup('high', hub, listing && (filter === 'all' || filter === 'high'))
  const medium = useGroup('medium', hub, listing && (filter === 'all' || filter === 'medium'))
  const low = useGroup('low', hub, listing && (filter === 'all' || filter === 'low'))
  const groups = { high, medium, low }
  const visible = LEVELS.filter((level) => filter === 'all' || filter === level)

  const current = useMemo(() => {
    const all = visible.flatMap((level) => groups[level].items)
    return all.find((c) => c.connection_id === selected?.connection_id) ?? all[0] ?? null
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, filter, high.items, medium.items, low.items])

  const asOf = [high, medium, low].find((g) => g.asOf)?.asOf ?? null

  const propose = (id: string) => setProposed((s) => new Set(s).add(id))
  const withdraw = (id: string) =>
    setProposed((s) => {
      const next = new Set(s)
      next.delete(id)
      return next
    })

  if (detailId !== null)
    return (
      <div className="app" data-glisse-backdrop>
        <header className="site">
          <Banner />
        </header>
        <DetailView id={detailId} proposed={proposed.has(detailId)} onPropose={propose} onWithdraw={withdraw} />
      </div>
    )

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
          onPropose={propose}
          onWithdraw={withdraw}
        />
      </div>
      </main>
    </div>
  )
}
