/**
 * The canvas layout: a pure, deterministic function of stored intent (each
 * section's width, columns, order and `after`, and the person's moves and
 * sizes) plus measured object heights. Same input, same layout; nothing
 * random, nothing read from the DOM. The agent never gives coordinates.
 *
 * - Inside a section: 16 px sides, 30 px top (the title chip), 12 px between
 *   objects, masonry columns (each object goes to the shortest column).
 * - Sections without `after` start columns, left to right after the landing
 *   card; a section `after` another sits below it, so growth pushes the ones
 *   below down. A chain taller than COLUMN_MAX continues in a new column to
 *   its right (an agent that chains every section still gets a spread-out
 *   canvas, not one tall column). Columns wrap to a new row past ROW_MAX.
 * - Node cards (248 x 112) sit in a gutter left of the first section they
 *   touch, 40 px clear, with connectors to every section they touch.
 * - A section you moved sits where you put it (its followers below it); a
 *   section you sized keeps its size, and what doesn't fit is counted as
 *   folded ("+N from Claude Code · Grow to fit").
 * - Every position lands on the 10 px grid.
 */

export const PAD_X = 16
export const PAD_TOP = 30
export const PAD_BOTTOM = 16
export const OBJ_GAP = 12
export const EMPTY_H = 72
export const NODE_W = 248
export const NODE_H = 112
export const NODE_CLEAR = 40
export const NODE_STACK = 24
export const SNAP = 10
export const ROW_MAX = 5400
/** A column of chained sections turns into a new column past this height. */
export const COLUMN_MAX = 1800

export interface Rect {
  x: number
  y: number
  w: number
  h: number
}

export interface SectionIntent {
  id: number
  width: number
  columns: number
  after: number | null
  x: number | null
  y: number | null
  w: number | null
  h: number | null
  objects: number[]
}

export interface LayoutInput {
  /** The landing card's measured size. */
  landing: { w: number; h: number }
  sections: SectionIntent[]
  nodes: { id: number; touches: number[] }[]
  /** Object id -> height (measured, or estimated before it is measured). */
  heights: ReadonlyMap<number, number>
  /** Fallback height for an object not in `heights`. */
  fallback: number
  /** The layer's gap between sections: 200 at the root, 220 in an area. */
  gap: number
}

export interface SectionLayout {
  rect: Rect
  /** Objects, relative to the section's top-left. */
  objects: Map<number, Rect>
  /** The height the contents need at this width. */
  contentH: number
  /** Objects that don't fit a size you gave it. */
  folded: number[]
  objectW: number
}

export interface Connector {
  node: number
  section: number
  from: { x: number; y: number }
  to: { x: number; y: number }
}

export interface Layout {
  landing: Rect
  sections: Map<number, SectionLayout>
  nodes: Map<number, Rect>
  connectors: Connector[]
  bounds: Rect
}

export const snap = (v: number) => Math.round(v / SNAP) * SNAP

export function objectWidth(width: number, columns: number): number {
  return Math.floor((width - 2 * PAD_X - (columns - 1) * OBJ_GAP) / columns)
}

/** Masonry inside one section: each object to the shortest column, leftmost on ties. */
export function layoutSection(s: SectionIntent, heights: ReadonlyMap<number, number>, fallback: number) {
  const width = s.w ?? s.width
  const ow = objectWidth(width, s.columns)
  const cols = new Array(s.columns).fill(0) as number[]
  const objects = new Map<number, Rect>()
  for (const id of s.objects) {
    let col = 0
    for (let c = 1; c < cols.length; c++) if (cols[c] < cols[col]) col = c
    const h = Math.max(1, Math.round(heights.get(id) ?? fallback))
    objects.set(id, { x: PAD_X + col * (ow + OBJ_GAP), y: PAD_TOP + cols[col], w: ow, h })
    cols[col] += h + OBJ_GAP
  }
  const inner = s.objects.length ? Math.max(...cols) - OBJ_GAP : EMPTY_H
  const contentH = PAD_TOP + inner + PAD_BOTTOM
  const height = s.h ?? Math.ceil(contentH / SNAP) * SNAP
  const folded =
    s.h === null ? [] : s.objects.filter((id) => {
      const r = objects.get(id)!
      return r.y + r.h > s.h! - PAD_BOTTOM
    })
  return { width, height, objects, contentH, folded, objectW: ow }
}

function union(rects: Rect[]): Rect {
  if (!rects.length) return { x: 0, y: 0, w: 0, h: 0 }
  const x0 = Math.min(...rects.map((r) => r.x))
  const y0 = Math.min(...rects.map((r) => r.y))
  const x1 = Math.max(...rects.map((r) => r.x + r.w))
  const y1 = Math.max(...rects.map((r) => r.y + r.h))
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }
}

export function layout(input: LayoutInput): Layout {
  const gap = input.gap
  const sections = [...input.sections].sort((a, b) => a.id - b.id)
  const byId = new Map(sections.map((s) => [s.id, s]))
  const inner = new Map(sections.map((s) => [s.id, layoutSection(s, input.heights, input.fallback)]))
  const moved = (s: SectionIntent) => s.x !== null && s.y !== null

  // Chains: a section follows its `after` (when that exists and isn't itself).
  const followers = new Map<number, SectionIntent[]>()
  const heads: SectionIntent[] = []
  const anchored: SectionIntent[] = []
  for (const s of sections) {
    if (moved(s)) {
      anchored.push(s)
      continue
    }
    const parent = s.after !== null && s.after !== s.id ? byId.get(s.after) : undefined
    if (parent) followers.set(parent.id, [...(followers.get(parent.id) ?? []), s])
    else heads.push(s)
  }
  // Each column: a head and everything after it, depth first, in id order.
  // A follower of a moved section stays with it, not in a column.
  const chain = (s: SectionIntent, seen: Set<number>): SectionIntent[] => {
    if (seen.has(s.id)) return []
    seen.add(s.id)
    return [s, ...(followers.get(s.id) ?? []).filter((f) => !moved(f)).flatMap((f) => chain(f, seen))]
  }
  const seen = new Set<number>()
  const chains = heads.map((h) => chain(h, seen))
  // A cycle of `after`s leaves sections unplaced: they start columns too.
  for (const s of sections) if (!seen.has(s.id) && !moved(s)) chains.push(chain(s, seen))
  // A chain taller than COLUMN_MAX continues in the next column, in order.
  const columns: SectionIntent[][] = []
  for (const ch of chains) {
    let col: SectionIntent[] = []
    let h = 0
    for (const s of ch) {
      const sh = inner.get(s.id)!.height
      if (col.length && h + sh > COLUMN_MAX) {
        columns.push(col)
        col = []
        h = 0
      }
      col.push(s)
      h += sh + gap
    }
    if (col.length) columns.push(col)
  }

  // Which column each node card goes beside: its first touched section's.
  const columnOf = new Map<number, number>()
  columns.forEach((col, i) => col.forEach((s) => columnOf.set(s.id, i)))
  const nodesIn = new Map<number, { id: number; touches: number[] }[]>()
  const loose: { id: number; touches: number[] }[] = []
  const anchoredNodes: { id: number; section: number }[] = []
  for (const n of [...input.nodes].sort((a, b) => a.id - b.id)) {
    const first = n.touches.find((t) => byId.has(t))
    if (first === undefined) loose.push(n)
    else if (columnOf.has(first)) {
      const c = columnOf.get(first)!
      nodesIn.set(c, [...(nodesIn.get(c) ?? []), n])
    } else anchoredNodes.push({ id: n.id, section: first })
  }

  const out = new Map<number, SectionLayout>()
  const nodeRects = new Map<number, Rect>()
  const landing: Rect = { x: 0, y: 0, w: snap(input.landing.w), h: snap(input.landing.h) }
  // Cards for nodes that touch nothing: under the landing card.
  let ly = landing.y + landing.h + NODE_CLEAR
  for (const n of loose) {
    nodeRects.set(n.id, { x: 0, y: snap(ly), w: NODE_W, h: NODE_H })
    ly += NODE_H + NODE_STACK
  }
  const landingColBottom = loose.length ? ly - NODE_STACK : landing.y + landing.h

  let x = landing.x + landing.w + gap
  let rowY = 0
  let rowBottom = landingColBottom
  for (let c = 0; c < columns.length; c++) {
    const col = columns[c]
    const colW = Math.max(...col.map((s) => inner.get(s.id)!.width))
    const gutter = nodesIn.has(c) ? NODE_W + NODE_CLEAR : 0
    if (x + gutter + colW > ROW_MAX && x > 0) {
      rowY = snap(rowBottom + gap)
      x = 0
    }
    const sx = snap(x + gutter)
    let y = rowY
    for (const s of col) {
      const l = inner.get(s.id)!
      out.set(s.id, {
        rect: { x: sx, y: snap(y), w: l.width, h: l.height },
        objects: l.objects,
        contentH: l.contentH,
        folded: l.folded,
        objectW: l.objectW,
      })
      y = snap(y) + l.height + gap
    }
    let bottom = y - gap
    // Node cards in the gutter, from their section's top, stacked.
    let ny = -Infinity
    for (const n of nodesIn.get(c) ?? []) {
      const top = out.get(n.touches.find((t) => columnOf.get(t) === c)!)!.rect.y
      const yy = snap(Math.max(top, ny))
      nodeRects.set(n.id, { x: snap(x), y: yy, w: NODE_W, h: NODE_H })
      ny = yy + NODE_H + NODE_STACK
      bottom = Math.max(bottom, yy + NODE_H)
    }
    rowBottom = Math.max(rowBottom, bottom)
    x = sx + colW + gap
  }

  // Sections you moved, and whatever follows them.
  const placeMoved = (s: SectionIntent, sx: number, sy: number, seenM: Set<number>) => {
    if (seenM.has(s.id)) return
    seenM.add(s.id)
    const l = inner.get(s.id)!
    out.set(s.id, {
      rect: { x: snap(sx), y: snap(sy), w: l.width, h: l.height },
      objects: l.objects,
      contentH: l.contentH,
      folded: l.folded,
      objectW: l.objectW,
    })
    let y = snap(sy) + l.height + gap
    for (const f of followers.get(s.id) ?? []) {
      if (moved(f)) continue
      placeMoved(f, sx, y, seenM)
      y = out.get(f.id)!.rect.y + out.get(f.id)!.rect.h + gap
    }
  }
  const seenM = new Set<number>()
  for (const s of anchored) placeMoved(s, s.x!, s.y!, seenM)
  for (const n of anchoredNodes) {
    const r = out.get(n.section)
    if (r) nodeRects.set(n.id, { x: snap(r.rect.x - NODE_CLEAR - NODE_W), y: r.rect.y, w: NODE_W, h: NODE_H })
  }

  const connectors: Connector[] = []
  for (const n of [...input.nodes].sort((a, b) => a.id - b.id)) {
    const nr = nodeRects.get(n.id)
    if (!nr) continue
    for (const t of n.touches) {
      const sr = out.get(t)?.rect
      if (!sr) continue
      const right = sr.x >= nr.x + nr.w
      const left = sr.x + sr.w <= nr.x
      const fromX = right ? nr.x + nr.w : left ? nr.x : nr.x + nr.w / 2
      const toX = right ? sr.x : left ? sr.x + sr.w : sr.x + sr.w / 2
      const midY = nr.y + nr.h / 2
      const toY = right || left ? Math.min(Math.max(midY, sr.y + 30), sr.y + sr.h - 30) : sr.y > nr.y ? sr.y : sr.y + sr.h
      const fromY = right || left ? midY : sr.y > nr.y ? nr.y + nr.h : nr.y
      connectors.push({ node: n.id, section: t, from: { x: fromX, y: fromY }, to: { x: toX, y: toY } })
    }
  }

  const bounds = union([landing, ...[...out.values()].map((s) => s.rect), ...nodeRects.values()])
  return { landing, sections: out, nodes: nodeRects, connectors, bounds }
}
