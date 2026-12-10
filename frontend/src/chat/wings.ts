import type { ThreadMessage, ThreadRef } from '../api/types'

export const WING_LATEST = 4

/** Wing cards: the thread's refs, alternating left and right, latest last. */
export function wingsOf(messages: ThreadMessage[]): { left: ThreadRef[]; right: ThreadRef[] } {
  const refs = messages.flatMap((m) => m.refs)
  const seen = new Set<number>()
  const unique = refs.filter((r) => (seen.has(r.object.id) ? false : (seen.add(r.object.id), true)))
  return {
    left: unique.filter((_, i) => i % 2 === 1),
    right: unique.filter((_, i) => i % 2 === 0),
  }
}
