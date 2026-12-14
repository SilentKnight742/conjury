/** Only the person's own navigation records a visit; Follow's swap never does. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const fake = vi.hoisted(() => ({ enter: vi.fn(async () => ({})) }))
vi.mock('../api/client', () => ({ api: fake }))

import { useFollowSwap, useGoTo } from './navigation'

const noop = () => undefined

function Where() {
  const loc = useLocation()
  return <output aria-label="where">{loc.pathname + loc.search}</output>
}

function Harness({ away }: { away: number | null }) {
  const goTo = useGoTo(1, noop)
  const [left, setLeft] = useState<number | null>(null)
  useFollowSwap(away, goTo, 3, setLeft)
  return (
    <>
      <Where />
      <span>{left ?? '-'}</span>
      <button type="button" onClick={() => goTo(5)}>
        Trail
      </button>
    </>
  )
}

function mount(away: number | null) {
  return render(
    <MemoryRouter initialEntries={['/spaces/1']}>
      <Routes>
        <Route path="*" element={<Harness away={away} />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('navigation', () => {
  beforeEach(() => {
    // Only what the countdown uses: faking React's own scheduling made the
    // first render slow under a loaded run.
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
    fake.enter.mockClear()
  })
  afterEach(() => {
    cleanup()
    vi.useRealTimers()
  })

  it('a Follow swap moves to the agent\'s canvas and records no visit', () => {
    mount(7)
    act(() => {
      vi.advanceTimersByTime(3500)
    })
    expect(screen.getByLabelText('where').textContent).toBe('/spaces/1/at/7?follow=1')
    expect(fake.enter).not.toHaveBeenCalled()
  })

  it('the person\'s own navigation records a visit', () => {
    mount(null)
    fireEvent.click(screen.getByText('Trail'))
    expect(screen.getByLabelText('where').textContent).toBe('/spaces/1/at/5')
    expect(fake.enter).toHaveBeenCalledWith(5)
  })
})
