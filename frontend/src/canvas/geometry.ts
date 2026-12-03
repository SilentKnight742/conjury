/** Canvas geometry: the 20 px grid, free spots, card sizes, the preview rect. */

export const GRID = 20
export const GAP = 20
export const NODE_W = 300
export const PREVIEW_W = 600
export const PREVIEW_H = 700
export const INSET = 20

export interface Rect {
  x: number
  y: number
  w: number
  h: number
}

export const snap = (v: number) => Math.round(v / GRID) * GRID

/** Card height for n signals: 28 + 22 + 10 + 36n + 8(n - 1); quiet cards are shorter. */
export function cardHeight(signals: number, facts: boolean): number {
  if (signals > 0) return 28 + 22 + 10 + 36 * signals + 8 * (signals - 1)
  return facts ? 96 : 64
}

export function overlaps(a: Rect, b: Rect, gap = GAP): boolean {
  return a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap
}

/** The nearest grid spot to `want` that keeps `gap` from every other rect. */
export function freeSpot(want: Rect, others: Rect[], bounds = { w: 4000, h: 4000 }): Rect {
  const start = { ...want, x: snap(want.x), y: snap(want.y) }
  if (!others.some((o) => overlaps(start, o))) return start
  for (let r = 1; r < 200; r++) {
    let best: Rect | null = null
    let bestD = Infinity
    for (let dx = -r; dx <= r; dx++)
      for (const dy of [-r, r]) {
        for (const [ax, ay] of [
          [dx, dy],
          [dy, dx],
        ]) {
          const c = { ...start, x: start.x + ax * GRID, y: start.y + ay * GRID }
          if (c.x < 0 || c.y < 0 || c.x + c.w > bounds.w || c.y + c.h > bounds.h) continue
          if (others.some((o) => overlaps(c, o))) continue
          const d = (c.x - start.x) ** 2 + (c.y - start.y) ** 2
          if (d < bestD) {
            bestD = d
            best = c
          }
        }
      }
    if (best) return best
  }
  return start
}

/** The preview: 600 x 700 centred on the card, clamped `INSET` inside the canvas. */
export function previewRect(card: Rect, canvas: { w: number; h: number }): Rect {
  const w = Math.min(PREVIEW_W, canvas.w - 2 * INSET)
  const h = Math.min(PREVIEW_H, canvas.h - 2 * INSET)
  const x = Math.max(INSET, Math.min(canvas.w - INSET - w, card.x + card.w / 2 - w / 2))
  const y = Math.max(INSET, Math.min(canvas.h - INSET - h, card.y + card.h / 2 - h / 2))
  return { x, y, w, h }
}

/** The edge zone, in px from the canvas's visible edge, where a drag pans. */
export const EDGE = 96
const PAN_MIN = 3
const PAN_MAX = 48

/**
 * Pan speed in px per frame for a pointer `d` px inside an edge (negative
 * when past it): none outside the zone, then rising with the square of the
 * depth, so the edge itself pans fast and the zone's rim barely moves.
 */
export function edgeSpeed(d: number): number {
  if (d >= EDGE) return 0
  const t = Math.min(1, (EDGE - d) / EDGE)
  return Math.round(PAN_MIN + (PAN_MAX - PAN_MIN) * t * t)
}
