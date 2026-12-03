/** The approved outline as Activity stages. */
import type { Outline, SpaceStatus } from '../api/types'

export function stages(outlines: Outline[], status: SpaceStatus, rootDone: boolean) {
  const items = outlines.filter((o) => o.status === 'approved').flatMap((o) => o.items.filter((i) => i.status === 'approved'))
  const out: { label: string; state: 'done' | 'you' | 'next' | 'now' }[] = []
  const waitingOnYou = status.questions.open > 0 && status.outline.approved
  let current = false
  for (const i of items) {
    const done = i.root ? rootDone : i.node !== null
    if (!done && i.deferred && !current && waitingOnYou) {
      out.push({ label: 'Your pick', state: 'you' })
      current = true
    }
    const state = done ? 'done' : !current ? 'now' : 'next'
    if (state === 'now') current = true
    out.push({ label: i.title, state })
  }
  return out
}
