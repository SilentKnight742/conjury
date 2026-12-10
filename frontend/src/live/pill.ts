/** The header pill: what the agent is doing, from the space's status. */
import type { Question, SpaceStatus } from '../api/types'

export type PillTone = 'idle' | 'busy' | 'you' | 'none' | 'paused'

export interface Pill {
  tone: PillTone
  text: string
}

/** How long after its last write the agent still counts as building. */
export const BUSY_MS = 10_000

export function agentPill(status: SpaceStatus, questions: Question[] = [], now = Date.now()): Pill {
  const o = status.outline
  const unbuilt = o.approved && o.built < o.nodes
  if (!status.agent.connected) {
    if (status.agent.paused) return { tone: 'paused', text: `Claude Code paused · run ${status.agent.resume ?? '/mcp__conjury__map'} to resume` }
    if (unbuilt) return { tone: 'paused', text: 'Claude Code disconnected · build paused' }
    return { tone: 'none', text: 'No agent connected' }
  }
  if (o.pending !== null) return { tone: 'you', text: 'Claude Code is waiting for your approval' }
  const open = questions.filter((q) => !q.answer)
  if (open.length) {
    if (!o.approved) return { tone: 'you', text: `Claude Code has ${open.length} question${open.length === 1 ? '' : 's'}` }
    const ask = open[0].text.replace(/\.$/, '')
    return { tone: 'you', text: `Waiting for you · ${ask.charAt(0).toLowerCase()}${ask.slice(1)}` }
  }
  if (status.last_agent_write && now - status.last_agent_write < BUSY_MS)
    return { tone: 'busy', text: 'Claude Code is building' }
  if (!o.approved && !status.questions.asked) return { tone: 'busy', text: 'Claude Code is reading the repo' }
  return { tone: 'idle', text: 'Claude Code connected · idle' }
}
