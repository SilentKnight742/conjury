import { describe, expect, it } from 'vitest'
import type { EventRow } from '../api/types'
import { agentAt } from './agent'

const ev = (id: number, time: number, ops: EventRow['operations'], actor = 'agent:1'): EventRow => ({
  id,
  space_id: 1,
  time,
  actor,
  on_behalf_of: null,
  cause_id: null,
  status: 'applied',
  tainted: false,
  operations: ops,
  refusal: null,
  nodes: [7],
})

describe('where the agent is', () => {
  it('names its latest action and the canvas it works on', () => {
    const events = [
      ev(1, 1000, [{ op: 'create_record', id: 40, node: 7, shape: 'code.explanation@1' }]),
      ev(2, 2000, [{ op: 'place', id: 90, canvas: 7, section_id: 3 }]),
    ]
    expect(agentAt(events, 3000)).toMatchObject({ canvas: 7, placement: 90, doing: 'adding to the canvas', event: 2 })
  })

  it('maps a node on its parent', () => {
    const events = [ev(3, 1000, [{ op: 'create_node', id: 50, parent: 12, title: 'cursor.rs' }])]
    expect(agentAt(events, 1500)).toMatchObject({ canvas: 12, doing: 'mapping cursor.rs', placement: null })
  })

  it('is idle after a while, and ignores the person', () => {
    expect(agentAt([ev(1, 1000, [{ op: 'place', id: 9, canvas: 7, section_id: 3 }])], 1000 + 60_000)).toBeNull()
    expect(agentAt([ev(1, 1000, [{ op: 'place', id: 9, canvas: 7, section_id: 3 }], 'user:abc')], 1500)).toBeNull()
  })
})
