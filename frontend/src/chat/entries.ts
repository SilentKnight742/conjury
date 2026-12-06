import type { Message } from '../api/types'
import { actorKind } from '../lib/format'

export type ChatEntry =
  | { kind: 'user' | 'agent'; id: number; text: string }
  | { kind: 'acts'; id: number; lines: string[] }

/** Consecutive action lines become one block of mono lines. */
export function chatEntries(messages: Message[]): ChatEntry[] {
  const out: ChatEntry[] = []
  for (const m of messages) {
    const text = String(m.text.value ?? '')
    if (m.kind === 'action') {
      const last = out[out.length - 1]
      if (last?.kind === 'acts') last.lines.push(text)
      else out.push({ kind: 'acts', id: m.id, lines: [text] })
    } else out.push({ kind: actorKind(m.author) === 'user' ? 'user' : 'agent', id: m.id, text })
  }
  return out
}
