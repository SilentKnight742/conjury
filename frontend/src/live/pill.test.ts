import { describe, expect, it } from 'vitest'
import type { Question, SpaceStatus } from '../api/types'
import { agentPill } from './pill'

const status = (over: Partial<SpaceStatus> = {}, outline: Partial<SpaceStatus['outline']> = {}): SpaceStatus =>
  ({
    space: { id: 1 } as SpaceStatus['space'],
    brief: {},
    agent: { connected: true },
    connections: 1,
    now: 0,
    last_agent_write: null,
    questions: { open: 0, asked: 1, this_round_open: 0 },
    outline: { pending: null, approved: true, nodes: 4, built: 4, waiting: [], ...outline },
    counts: { records: 0, events: 0, gaps: 0 },
    ...over,
  }) as SpaceStatus

const q = (text: string, answered = false) => ({ id: 1, text, answer: answered ? { value: 'x', mark: 'none' } : null }) as Question

describe('the agent pill', () => {
  it('covers every state', () => {
    expect(agentPill(status({ agent: { connected: false } }, { approved: false, nodes: 0, built: 0 })).text).toBe('No agent connected')
    expect(agentPill(status({ agent: { connected: false } }, { built: 2, waiting: ['Candidate issues'] }))).toEqual({
      tone: 'paused',
      text: 'Claude Code disconnected · build paused',
    })
    expect(agentPill(status({}, { pending: 5 })).text).toBe('Claude Code is waiting for your approval')
    expect(agentPill(status({}, { approved: false }), [q('A?'), q('B?')]).text).toBe('Claude Code has 2 questions')
    expect(agentPill(status(), [q('Pick one to create My issue')]).text).toBe('Waiting for you · pick one to create My issue')
    expect(agentPill(status({ last_agent_write: 1000 }), [], 5000).tone).toBe('busy')
    expect(agentPill(status({ last_agent_write: 1000 }), [], 60_000).text).toBe('Claude Code connected · idle')
  })
})
