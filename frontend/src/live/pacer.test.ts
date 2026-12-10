import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { BURST_MS, MAX_QUEUED_MS, Pacer } from './pacer'

describe('agent-event pacing', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  const make = () => {
    const shown: { ids: number[]; jump: boolean; at: number }[] = []
    const p = new Pacer((ids, jump) => shown.push({ ids, jump, at: Date.now() }), {
      set: (fn, ms) => setTimeout(fn, ms) as unknown as number,
      clear: (id) => clearTimeout(id),
    })
    return { p, shown }
  }

  it('plays a burst one object at a time, 80 ms apart', () => {
    const { p, shown } = make()
    const t0 = Date.now()
    p.push([1, 2, 3])
    expect(shown.map((s) => s.ids)).toEqual([[1]])
    vi.advanceTimersByTime(BURST_MS)
    expect(shown.map((s) => s.ids)).toEqual([[1], [2]])
    vi.advanceTimersByTime(BURST_MS)
    expect(shown.map((s) => s.ids)).toEqual([[1], [2], [3]])
    expect(shown.map((s) => s.at - t0)).toEqual([0, 80, 160])
    expect(shown.every((s) => !s.jump)).toBe(true)
  })

  it('jumps to the latest state, without motion, past 600 ms queued', () => {
    const { p, shown } = make()
    const many = Array.from({ length: MAX_QUEUED_MS / BURST_MS + 2 }, (_, i) => i + 1)
    p.push(many)
    expect(shown).toHaveLength(1)
    expect(shown[0]).toMatchObject({ ids: many, jump: true })
    expect(p.pending).toBe(0)
  })

  it('never lags the agent: a long stream stays within 600 ms', () => {
    const { p, shown } = make()
    // The agent adds one object every 20 ms for 3 s: faster than 80 ms apart.
    let id = 0
    for (let t = 0; t < 3000; t += 20) {
      p.push([++id])
      vi.advanceTimersByTime(20)
      expect(p.pending * BURST_MS).toBeLessThanOrEqual(MAX_QUEUED_MS)
    }
    vi.advanceTimersByTime(MAX_QUEUED_MS)
    expect(shown.flatMap((s) => s.ids)).toEqual(Array.from({ length: id }, (_, i) => i + 1))
    expect(shown.some((s) => s.jump)).toBe(true)
  })

  it('reveals each object once, and flushes what is left', () => {
    const { p, shown } = make()
    p.push([1, 2])
    p.push([2, 3])
    p.flush()
    expect(shown.flatMap((s) => s.ids)).toEqual([1, 2, 3])
    expect(shown[shown.length - 1].jump).toBe(true)
  })
})
