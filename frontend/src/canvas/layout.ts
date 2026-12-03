/**
 * Where everything on a canvas goes. Widgets claim their space first (at
 * their measured height, since a widget grows with its records), then node
 * cards, then dashed cards. Every item goes through `freeSpot`, so nothing
 * overlaps: a saved place that now collides moves to the nearest free spot.
 */
import type { Canvas, ChildCard, Ghost, Widget } from '../api/types'
import { NODE_W, cardHeight, freeSpot, type Rect } from './geometry'

export type Item =
  | { kind: 'node'; key: string; rect: Rect; node: ChildCard }
  | { kind: 'ghost'; key: string; rect: Rect; ghost: Ghost }
  | { kind: 'widget'; key: string; rect: Rect; widget: Widget }

export function layout(
  canvas: Canvas,
  moved: Map<string, { x: number; y: number }>,
  building: boolean,
  width: number,
  heights: Map<string, number> = new Map(),
): Item[] {
  const items: Item[] = []
  const rects: Rect[] = []
  const place = (key: string, want: Rect) => {
    const m = moved.get(key)
    const rect = freeSpot(m ? { ...want, ...m } : want, rects)
    rects.push(rect)
    return rect
  }
  for (const w of canvas.widgets) {
    const p = w.placement
    const key = `widget:${w.id}`
    const h = heights.get(key) ?? p?.h ?? 300
    items.push({ kind: 'widget', key, widget: w, rect: place(key, { x: p?.x ?? 20, y: p?.y ?? 60, w: p?.w ?? 380, h }) })
  }
  for (const n of canvas.children) {
    const signals = Math.min(2, n.signals.length)
    const h = cardHeight(signals, building && n.counts.length > 0)
    const p = n.placement
    const key = `node:${n.id}`
    items.push({ kind: 'node', key, node: n, rect: place(key, { x: p?.x ?? 20, y: p?.y ?? 420, w: NODE_W, h }) })
  }
  // Dashed cards go to the right of the node cards, in their row.
  const cards = items.filter((i) => i.kind === 'node').map((i) => i.rect)
  let right = cards.length ? Math.max(...cards.map((r) => r.x + r.w)) + 40 : 20
  let rowY = cards.length ? Math.min(...cards.map((r) => r.y)) : 300
  if (right + NODE_W > width - 20) {
    // No room in the row: start a new one under everything.
    right = 20
    rowY = Math.max(300, ...rects.map((r) => r.y + r.h)) + 40
  }
  for (const g of canvas.ghosts) {
    const key = `ghost:${g.item}`
    items.push({ kind: 'ghost', key, ghost: g, rect: place(key, { x: right, y: rowY, w: NODE_W, h: 84 }) })
  }
  return items
}
