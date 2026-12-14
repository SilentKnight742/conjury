import type { ThreadMessage, ThreadRef } from '../api/types'

/** At most this many wing cards at a time (three a side). */
export const WING_MAX = 6

/** The message whose citations the wings show: the one you selected, or
 * else the latest reply. Actions (the agent's log lines) cite nothing. */
export function currentReply(messages: ThreadMessage[], selected: number | null): ThreadMessage | null {
  if (selected !== null) {
    const m = messages.find((x) => x.id === selected)
    if (m) return m
  }
  for (let i = messages.length - 1; i >= 0; i--) if (messages[i].kind === 'reply') return messages[i]
  return null
}

/** Wing cards: what one message cites, in citation order, alternating right
 * and left; none when it cites nothing; at most WING_MAX, the rest counted. */
export function wingsOf(message: ThreadMessage | null): { left: ThreadRef[]; right: ThreadRef[]; more: number } {
  const seen = new Set<number>()
  const unique = (message?.refs ?? []).filter((r) => (seen.has(r.object.id) ? false : (seen.add(r.object.id), true)))
  const shown = unique.slice(0, WING_MAX)
  return {
    left: shown.filter((_, i) => i % 2 === 1),
    right: shown.filter((_, i) => i % 2 === 0),
    more: unique.length - shown.length,
  }
}
