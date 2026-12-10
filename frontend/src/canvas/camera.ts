/**
 * The camera: one translate + scale on the world element. Screen = world x
 * zoom + (x, y). Zoom is bounded between "the whole canvas fits" and 1.6x;
 * at the bounds the camera stops (no rubber band). Pure functions only.
 */
import type { Rect } from './layout'

export interface Camera {
  x: number
  y: number
  z: number
}

export interface Viewport {
  w: number
  h: number
}

export const Z_MAX = 1.6
/** Room left around the canvas when it fits (rails, minimap, dock). */
export const FIT_MARGIN = 80

/** The zoom at which the whole canvas fits the viewport. */
export function fitZoom(bounds: Rect, vp: Viewport, margin = FIT_MARGIN): number {
  if (bounds.w <= 0 || bounds.h <= 0) return 1
  const z = Math.min((vp.w - 2 * margin) / bounds.w, (vp.h - 2 * margin) / bounds.h)
  return Math.max(0.02, Math.min(z, Z_MAX))
}

export function zBounds(bounds: Rect, vp: Viewport): [number, number] {
  return [Math.min(fitZoom(bounds, vp), 1), Z_MAX]
}

export function clampZ(z: number, [lo, hi]: [number, number]): number {
  return Math.min(hi, Math.max(lo, z))
}

/** Zoom by `factor` around a screen point, keeping that point still. */
export function zoomAt(cam: Camera, factor: number, px: number, py: number, range: [number, number]): Camera {
  const z = clampZ(cam.z * factor, range)
  const k = z / cam.z
  return { x: px - (px - cam.x) * k, y: py - (py - cam.y) * k, z }
}

/** A camera that shows the whole canvas, centred. */
export function fitCamera(bounds: Rect, vp: Viewport): Camera {
  const z = fitZoom(bounds, vp)
  return centreOn(bounds, vp, z)
}

/** A camera at zoom z with `r` centred in the viewport. */
export function centreOn(r: Rect, vp: Viewport, z: number): Camera {
  return { x: vp.w / 2 - (r.x + r.w / 2) * z, y: vp.h / 2 - (r.y + r.h / 2) * z, z }
}

/** Keep at least `keep` px of the canvas on screen: panning stops there. */
export function clampPan(cam: Camera, bounds: Rect, vp: Viewport, keep = 160): Camera {
  const left = bounds.x * cam.z + cam.x
  const right = (bounds.x + bounds.w) * cam.z + cam.x
  const top = bounds.y * cam.z + cam.y
  const bottom = (bounds.y + bounds.h) * cam.z + cam.y
  let { x, y } = cam
  if (right < keep) x += keep - right
  if (left > vp.w - keep) x -= left - (vp.w - keep)
  if (bottom < keep) y += keep - bottom
  if (top > vp.h - keep) y -= top - (vp.h - keep)
  return { ...cam, x, y }
}

/** The part of the world on screen. */
export function visibleWorld(cam: Camera, vp: Viewport): Rect {
  return { x: -cam.x / cam.z, y: -cam.y / cam.z, w: vp.w / cam.z, h: vp.h / cam.z }
}

export function contains(outer: Rect, inner: Rect): boolean {
  return inner.x >= outer.x && inner.y >= outer.y && inner.x + inner.w <= outer.x + outer.w && inner.y + inner.h <= outer.y + outer.h
}

/** Speed of the edge auto-pan while dragging: grows with depth into the edge zone. */
export const EDGE_ZONE = 56
export const EDGE_MAX = 28
export function edgeSpeed(pos: number, size: number): number {
  if (pos < EDGE_ZONE) return -EDGE_MAX * ((EDGE_ZONE - Math.max(pos, 0)) / EDGE_ZONE) ** 2
  if (pos > size - EDGE_ZONE) return EDGE_MAX * ((pos - (size - EDGE_ZONE)) / EDGE_ZONE) ** 2
  return 0
}

/** The minimap's box on screen (bottom-left, 16 px in; 236 + its 38 px footer). */
export function minimapBox(vp: Viewport): { x: number; y: number; w: number; h: number } {
  const narrow = vp.w < 1360
  const w = narrow ? 280 : 380
  const h = (narrow ? 176 : 236) + 40
  return { x: 16, y: vp.h - 16 - h, w, h }
}

/** Clear of the left rail. */
export const ARRIVE_X = 104
const ARRIVE_TOP = 40
const GAP = 24

/**
 * Where you arrive: the landing card near the top-left, never under the
 * minimap. Either it sits above the minimap (scaled to fit), or, when that
 * would make it much smaller, beside it at full height; whichever shows it
 * larger. At most 100 %, never below the zoom floor.
 */
export function arrivalCamera(landing: Rect, vp: Viewport, zMin: number): Camera {
  const mm = minimapBox(vp)
  const above = Math.min(1, (mm.y - GAP - ARRIVE_TOP) / landing.h)
  const beside = Math.min(1, (vp.h - ARRIVE_TOP - GAP) / landing.h)
  const useBeside = above < beside * 0.85
  const z = Math.max(zMin, useBeside ? beside : above)
  const x = useBeside ? mm.x + mm.w + GAP + 8 : ARRIVE_X
  return { x: x - landing.x * z, y: ARRIVE_TOP - landing.y * z, z }
}
