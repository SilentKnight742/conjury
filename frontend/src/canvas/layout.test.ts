import { describe, expect, it } from 'vitest'
import { layout, layoutSection, objectWidth, type LayoutInput, type Rect, type SectionIntent } from './layout'

const sec = (id: number, extra: Partial<SectionIntent> = {}): SectionIntent => ({
  id,
  width: 820,
  columns: 2,
  after: null,
  x: null,
  y: null,
  w: null,
  h: null,
  objects: [],
  ...extra,
})

function input(sections: SectionIntent[], extra: Partial<LayoutInput> = {}): LayoutInput {
  return {
    landing: { w: 560, h: 420 },
    sections,
    nodes: [],
    heights: new Map(),
    fallback: 80,
    gap: 200,
    ...extra,
  }
}

const overlaps = (a: Rect, b: Rect) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h

function serial(l: ReturnType<typeof layout>) {
  return JSON.stringify({
    landing: l.landing,
    sections: [...l.sections.entries()].map(([k, v]) => [k, v.rect, [...v.objects.entries()], v.folded]),
    nodes: [...l.nodes.entries()],
    connectors: l.connectors,
    bounds: l.bounds,
  })
}

describe('object widths come from the section', () => {
  // blocks.md: (width - 32 - (columns - 1) x 12) / columns. (Its worked
  // examples, 345 and 382, don't follow its own formula; the formula wins.)
  it('follows the formula in blocks.md', () => {
    expect(objectWidth(1100, 3)).toBe(348)
    expect(objectWidth(820, 2)).toBe(388)
    expect(objectWidth(860, 1)).toBe(828)
  })
})

describe('masonry inside a section', () => {
  it('puts each object in the shortest column, leftmost on ties', () => {
    const heights = new Map([
      [1, 100],
      [2, 60],
      [3, 50],
      [4, 40],
    ])
    const l = layoutSection(sec(1, { objects: [1, 2, 3, 4] }), heights, 80)
    expect(l.objects.get(1)).toEqual({ x: 16, y: 30, w: 388, h: 100 })
    expect(l.objects.get(2)).toEqual({ x: 416, y: 30, w: 388, h: 60 })
    expect(l.objects.get(3)).toEqual({ x: 416, y: 102, w: 388, h: 50 }) // column 2 is shorter
    expect(l.objects.get(4)).toEqual({ x: 16, y: 142, w: 388, h: 40 })
    expect(l.contentH).toBe(30 + 152 + 16) // the taller column: 100 + 12 + 40
  })
})

describe('the canvas layout', () => {
  const sections = [
    sec(1, { objects: [11, 12, 13] }),
    sec(2, { width: 1200, columns: 5, objects: [21, 22] }),
    sec(3, { after: 1, objects: [31] }),
    sec(4, { after: 2 }),
    sec(5, { after: 3, objects: [51, 52] }),
  ]

  it('is the same for the same input', () => {
    const a = layout(input(sections))
    const b = layout(input([...sections].reverse()))
    expect(serial(a)).toBe(serial(b))
    expect(serial(layout(input(sections)))).toBe(serial(a))
  })

  it('starts with the landing card and stacks sections after their `after`', () => {
    const l = layout(input(sections))
    expect(l.landing).toEqual({ x: 0, y: 0, w: 560, h: 420 })
    const r = (id: number) => l.sections.get(id)!.rect
    expect(r(1).x).toBe(760) // landing 560 + gap 200
    expect(r(3).x).toBe(r(1).x)
    expect(r(3).y).toBe(r(1).y + r(1).h + 200)
    expect(r(5).y).toBe(r(3).y + r(3).h + 200)
    expect(r(2).x).toBe(r(1).x + 820 + 200)
    expect(r(4).y).toBe(r(2).y + r(2).h + 200)
  })

  it('never overlaps, and lands on the 10 px grid', () => {
    const l = layout(input(sections, { nodes: [{ id: 90, touches: [1, 4] }, { id: 91, touches: [1] }] }))
    const rects = [l.landing, ...[...l.sections.values()].map((s) => s.rect), ...l.nodes.values()]
    for (let i = 0; i < rects.length; i++) {
      expect(rects[i].x % 10).toBe(0)
      expect(rects[i].y % 10).toBe(0)
      for (let j = i + 1; j < rects.length; j++) expect(overlaps(rects[i], rects[j])).toBe(false)
    }
  })

  it('pushes the sections below down when one grows', () => {
    const before = layout(input(sections))
    const heights = new Map([[31, 400]])
    const after = layout(input(sections, { heights }))
    const grow = after.sections.get(3)!.rect.h - before.sections.get(3)!.rect.h
    expect(grow).toBe(400 - 80)  // both heights land on the grid
    expect(after.sections.get(5)!.rect.y - before.sections.get(5)!.rect.y).toBe(grow)
    expect(after.sections.get(2)!.rect).toEqual(before.sections.get(2)!.rect)
  })

  it('keeps your moves and sizes, and counts what folds', () => {
    const mine = sections.map((s) => (s.id === 3 ? { ...s, x: 5000, y: 3000 } : s.id === 5 ? { ...s, w: 820, h: 120 } : s))
    const l = layout(input(mine, { heights: new Map([[51, 100], [52, 100]]) }))
    expect(l.sections.get(3)!.rect).toMatchObject({ x: 5000, y: 3000 })
    // 5 follows 3: it moved with it.
    expect(l.sections.get(5)!.rect.x).toBe(5000)
    expect(l.sections.get(5)!.rect.h).toBe(120)
    expect(l.sections.get(5)!.folded).toEqual([51, 52])
    expect(l.sections.get(5)!.contentH).toBe(30 + 100 + 16)
  })

  it('puts node cards beside what they touch, with connectors', () => {
    const l = layout(input(sections, { nodes: [{ id: 90, touches: [1, 2] }, { id: 91, touches: [] }] }))
    const s1 = l.sections.get(1)!.rect
    const n = l.nodes.get(90)!
    expect(n.x + n.w + 40).toBeLessThanOrEqual(s1.x)
    expect(n.y).toBe(s1.y)
    expect(l.connectors.filter((c) => c.node === 90).map((c) => c.section)).toEqual([1, 2])
    // A node touching nothing sits under the landing card.
    expect(l.nodes.get(91)!.y).toBeGreaterThan(l.landing.y + l.landing.h)
  })

  it('survives an `after` cycle and a missing `after`', () => {
    const l = layout(input([sec(1, { after: 2 }), sec(2, { after: 1 }), sec(3, { after: 99 })]))
    expect([...l.sections.keys()].sort()).toEqual([1, 2, 3])
  })

  it('turns a long chain into several columns, in order (run 2: the root was one column)', () => {
    // Six sections, each `after` the one before, each ~490 px tall.
    const chained = [1, 2, 3, 4, 5, 6].map((id) =>
      sec(id, { after: id === 1 ? null : id - 1, objects: [id * 10, id * 10 + 1] }),
    )
    const heights = new Map(chained.flatMap((c) => c.objects.map((o) => [o, 400] as [number, number])))
    const l = layout(input(chained, { heights }))
    const r = (id: number) => l.sections.get(id)!.rect
    const xs = [...new Set([1, 2, 3, 4, 5, 6].map((id) => r(id).x))]
    expect(xs.length).toBeGreaterThan(1)
    // Reading order holds: down a column, then on to the next one.
    for (let id = 2; id <= 6; id++) {
      const sameCol = r(id).x === r(id - 1).x
      if (sameCol) expect(r(id).y).toBe(r(id - 1).y + r(id - 1).h + 200)
      else expect(r(id).x).toBeGreaterThan(r(id - 1).x)
    }
    for (const id of [1, 2, 3, 4, 5, 6]) expect(r(id).y + r(id).h).toBeLessThanOrEqual(1800 + 200)
    const rects = [l.landing, ...[...l.sections.values()].map((x) => x.rect)]
    for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) expect(overlaps(rects[i], rects[j])).toBe(false)
  })

  it('wraps to a new row when the columns get too wide', () => {
    const wide = [1, 2, 3, 4, 5, 6].map((id) => sec(id, { width: 1200, columns: 4 }))
    const l = layout(input(wide))
    expect(new Set([...l.sections.values()].map((s) => s.rect.y)).size).toBeGreaterThan(1)
  })
})
