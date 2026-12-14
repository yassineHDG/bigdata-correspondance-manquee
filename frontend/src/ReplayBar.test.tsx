import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import type { Meta } from './api'
import { ReplayBar } from './ReplayBar'

const meta = { decision_time_min: '2024-07-01T12:00:00Z', decision_time_max: '2024-07-01T12:03:00Z' } as Meta

function Harness() {
  const [clock, setClock] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)
  return <ReplayBar meta={meta} clock={clock} setClock={setClock} playing={playing} setPlaying={setPlaying} />
}

describe('barre de rejeu', () => {
  it('affiche l’horloge, recule et avance d’une minute sans sortir de la fenêtre', async () => {
    render(<Harness />)
    expect(screen.getByRole('note')).toHaveTextContent('flux rejoué')
    expect(screen.getByText('12:03 UTC')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '+1 min' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: '−1 min' }))
    expect(screen.getByText('12:02 UTC')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '−1 min' }))
    await userEvent.click(screen.getByRole('button', { name: '−1 min' }))
    expect(screen.getByText('12:00 UTC')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '−1 min' })).toBeDisabled()
  })
})
