/**
 * Agent-event pacing (motion.md; CLAUDE.md G3.5a-2 notes). What the agent
 * adds arrives in bursts; the screen reveals it one object at a time, 80 ms
 * apart, so each section grows visibly. When more than 600 ms of motion
 * would queue, it jumps to the latest state at once, with no per-item
 * motion: the screen never lags the agent by seconds.
 */
export const BURST_MS = 80
export const MAX_QUEUED_MS = 600

export interface Timers {
  set: (fn: () => void, ms: number) => number
  clear: (id: number) => void
}

const realTimers: Timers = {
  set: (fn, ms) => window.setTimeout(fn, ms),
  clear: (id) => window.clearTimeout(id),
}

export class Pacer {
  private queue: number[] = []
  private timer: number | null = null

  private reveal: (ids: number[], jump: boolean) => void
  private timers: Timers

  /** `reveal(ids, jump)`: show these now; `jump` means without motion. */
  constructor(reveal: (ids: number[], jump: boolean) => void, timers: Timers = realTimers) {
    this.reveal = reveal
    this.timers = timers
  }

  /** New arrivals, in the order the agent made them. */
  push(ids: number[]) {
    for (const id of ids) if (!this.queue.includes(id)) this.queue.push(id)
    if (this.queue.length * BURST_MS > MAX_QUEUED_MS) {
      this.flush(true)
      return
    }
    if (this.timer === null) this.tick()
  }

  /** Everything queued, now (the agent stopped, you left the layer). */
  flush(jump = true) {
    if (this.timer !== null) this.timers.clear(this.timer)
    this.timer = null
    const all = this.queue
    this.queue = []
    if (all.length) this.reveal(all, jump)
  }

  get pending(): number {
    return this.queue.length
  }

  /** Reveal the next one, then hold 80 ms before the one after (even when
   * nothing is queued yet: the next arrival waits its turn). */
  private tick = () => {
    this.timer = null
    const next = this.queue.shift()
    if (next === undefined) return
    this.reveal([next], false)
    this.timer = this.timers.set(this.tick, BURST_MS)
  }
}
