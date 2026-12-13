/** Refused writes stack in one corner, at most three, and fade on their own. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { EventRow } from '../api/types'
import { LiveContext, type Live } from '../live/context'

vi.mock('../api/client', () => ({ api: { send: vi.fn(async () => ({})) } }))

import { REFUSAL_MAX, REFUSAL_MS, RefusedToasts } from './Overlays'

const refused = (id: number, message = `as_of: bad ${id}`, time = Date.now()): EventRow => ({
  id,
  space_id: 1,
  time,
  actor: 'agent:1',
  on_behalf_of: null,
  cause_id: null,
  status: 'refused',
  tainted: false,
  operations: [],
  refusal: { index: 0, code: 'cell.kind', message },
})

function mount(events: EventRow[], connected = true) {
  const live: Live = {
    space: 1,
    activity: events.map((event) => ({ kind: 'event', event })),
    streamOpen: true,
    fresh: new Set(),
    ticked: new Set(),
    writing: new Set(),
  }
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <LiveContext.Provider value={live}>
        <RefusedToasts space={1} connected={connected} />
      </LiveContext.Provider>
    </QueryClientProvider>,
  )
}

describe('refused writes', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  })
  afterEach(() => {
    cleanup()
    vi.useRealTimers()
  })

  it(`stack in one place, newest first, at most ${REFUSAL_MAX}`, () => {
    mount([1, 2, 3, 4, 5].map((i) => refused(i)))
    const shown = screen.getAllByRole('alert')
    expect(shown).toHaveLength(REFUSAL_MAX)
    expect(shown[0].textContent).toContain('bad 5')
    expect(screen.getByLabelText('Refused writes').textContent).toContain('+2 more refused')
  })

  it('fade after a few seconds, and stay gone', () => {
    const { unmount } = mount([refused(1)])
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    act(() => {
      vi.advanceTimersByTime(REFUSAL_MS + 10)
    })
    expect(screen.queryByRole('alert')).toBeNull()
    unmount()
    mount([refused(1)])
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('do not replay old refusals when you open a space', () => {
    mount([refused(1, 'old', Date.now() - 3_600_000), refused(2, 'new')])
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    expect(screen.getByRole('alert').textContent).toContain('new')
  })

  it('keep one that asks you something until you answer or dismiss it', () => {
    mount([refused(1, "create node 'Benchmarks': not in the approved outline")])
    act(() => {
      vi.advanceTimersByTime(REFUSAL_MS * 3)
    })
    expect(screen.getByRole('alert').textContent).toContain('Ask for Benchmarks')
  })
})
