import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { FloatingWindow } from './FloatingWindow'

const KEY = 'conjury.win.test'

function Win({ reveal, title = 'RECORD' }: { reveal?: number; title?: string }) {
  return (
    <FloatingWindow storeKey={title === 'RECORD' ? KEY : `${KEY}.${title}`} title={title} width={600} height={500} at={{ right: 40, top: 80 }} reveal={reveal}>
      <p>record {reveal}</p>
    </FloatingWindow>
  )
}

const z = (el: HTMLElement) => Number(el.style.zIndex)

describe('a minimised window', () => {
  beforeEach(() => window.localStorage.clear())
  afterEach(cleanup)

  it('opens and comes to the front when an item is opened in it', () => {
    const { rerender } = render(
      <>
        <Win reveal={5} />
        <Win title="Activity" />
      </>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Minimise RECORD' }))
    expect(screen.getByRole('button', { name: 'Open RECORD' })).toBeTruthy()
    // Another window was touched last, so it is on top.
    fireEvent.pointerDown(screen.getByRole('region', { name: 'Activity' }))
    rerender(
      <>
        <Win reveal={9} />
        <Win title="Activity" />
      </>,
    )
    const record = screen.getByRole('region', { name: 'RECORD' })
    expect(screen.getByText('record 9')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Open RECORD' })).toBeNull()
    expect(z(record)).toBeGreaterThan(z(screen.getByRole('region', { name: 'Activity' })))
  })

  it('opens when a window remembered as minimised is opened again for an item', () => {
    window.localStorage.setItem(KEY, JSON.stringify({ left: 900, top: 700, min: true }))
    render(<Win reveal={3} />)
    expect(screen.getByRole('region', { name: 'RECORD' })).toBeTruthy()
  })

  it('stays minimised when nothing is opened in it', () => {
    window.localStorage.setItem(KEY, JSON.stringify({ left: 900, top: 700, min: true }))
    render(<Win />)
    expect(screen.getByRole('button', { name: 'Open RECORD' })).toBeTruthy()
  })
})
