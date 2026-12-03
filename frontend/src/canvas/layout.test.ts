import { describe, expect, it } from 'vitest'
import type { Canvas, ChildCard, Widget } from '../api/types'
import { edgeSpeed, freeSpot, overlaps, snap } from './geometry'
import { layout } from './layout'

const node = (id: number, x: number, y: number): ChildCard => ({
  id, space_id: 1, parent_id: 1, title: `n${id}`, created_event: 1, created_at: 0,
  placement: { id, canvas_id: 1, target: { type: 'node', id }, x, y, w: 300, h: 64, layer: 0, section: null },
  signals: [], signal_count: 0, counts: [], lead: null, item: null,
})
const widget = (id: number, x: number, y: number, h: number): Widget => ({
  id, node_id: 1, view: 'metric', title: 'Plan steps done', binding: { records: [] }, config: {}, records: [],
  placement: { id: 100 + id, canvas_id: 1, target: { type: 'widget', id }, x, y, w: 240, h, layer: 0, section: null },
})
const canvas = (widgets: Widget[], children: ChildCard[]): Canvas => ({
  node: { id: 1, space_id: 1, parent_id: null, title: 'lumen', created_event: 1, created_at: 0 },
  path: [], lead: null, item: null, counts: [], signals: [],
  rollup: { act_now: 0, needs_you: 0, watch: 0, changed: 0 },
  ghosts: [], widgets, records: [], children,
})

describe('root widgets take space', () => {
  it('moves a card saved on top of a widget to the nearest free spot', () => {
    const items = layout(canvas([widget(1, 20, 300, 120)], [node(2, 40, 340)]), new Map(), false, 1440)
    const [w, n] = items.map((i) => i.rect)
    expect(overlaps(n, w, 0)).toBe(false)
    expect(overlaps(n, w)).toBe(false)
  })

  it('uses the measured height, not the saved one, for a widget that grew', () => {
    const c = canvas([widget(1, 20, 300, 120)], [node(2, 20, 460)])
    const saved = layout(c, new Map(), false, 1440)
    expect(saved[1].rect).toMatchObject({ x: 20, y: 460 }) // clear of a 120 px widget
    const grown = layout(c, new Map(), false, 1440, new Map([['widget:1', 260]]))
    expect(grown[0].rect.h).toBe(260)
    expect(overlaps(grown[1].rect, grown[0].rect)).toBe(false)
  })

  it('a card dropped on a widget lands beside it, and a card moved there is moved off', () => {
    const items = layout(canvas([widget(1, 20, 300, 200)], [node(2, 400, 40)]), new Map(), false, 1440)
    const others = items.filter((i) => i.kind === 'widget').map((i) => i.rect)
    const foot = freeSpot({ x: snap(60), y: snap(330), w: 300, h: 64 }, others)
    expect(overlaps(foot, others[0])).toBe(false)
    const moved = layout(canvas([widget(1, 20, 300, 200)], [node(2, 400, 40)]), new Map([['node:2', { x: 60, y: 330 }]]), false, 1440)
    expect(overlaps(moved[1].rect, moved[0].rect)).toBe(false)
  })

  it('two widgets never overlap either', () => {
    const items = layout(canvas([widget(1, 20, 60, 200), widget(2, 40, 100, 200)], []), new Map(), false, 1440)
    expect(overlaps(items[0].rect, items[1].rect)).toBe(false)
  })
})

describe('edge auto-pan', () => {
  it('is still outside the zone and speeds up the deeper the pointer goes', () => {
    expect(edgeSpeed(200)).toBe(0)
    const speeds = [90, 70, 48, 24, 0, -40].map(edgeSpeed)
    for (let i = 1; i < speeds.length; i++) expect(speeds[i]).toBeGreaterThanOrEqual(speeds[i - 1])
    expect(speeds[4]).toBe(48)
    // Accelerating: the second half of the zone gains more than the first.
    expect(edgeSpeed(0) - edgeSpeed(48)).toBeGreaterThan(edgeSpeed(48) - edgeSpeed(95))
  })
})
