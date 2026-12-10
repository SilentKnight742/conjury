import { describe, expect, it } from 'vitest'
import { arrivalCamera, clampPan, edgeSpeed, fitCamera, fitZoom, minimapBox, visibleWorld, zBounds, zoomAt } from './camera'

const vp = { w: 1440, h: 844 }
const bounds = { x: 0, y: 0, w: 5000, h: 3000 }

describe('the camera', () => {
  it('fits the whole canvas, never past 1.6x', () => {
    expect(fitZoom(bounds, vp)).toBeCloseTo(Math.min((1440 - 160) / 5000, (844 - 160) / 3000))
    expect(fitZoom({ x: 0, y: 0, w: 100, h: 100 }, vp)).toBe(1.6)
    const cam = fitCamera(bounds, vp)
    const seen = visibleWorld(cam, vp)
    expect(seen.x).toBeLessThanOrEqual(0)
    expect(seen.x + seen.w).toBeGreaterThanOrEqual(5000)
  })

  it('zooms around the pointer and stops at the bounds', () => {
    const range = zBounds(bounds, vp)
    const cam = { x: 100, y: 50, z: 1 }
    const at = zoomAt(cam, 1.25, 700, 400, range)
    // The world point under the pointer stays under it.
    expect((700 - at.x) / at.z).toBeCloseTo((700 - cam.x) / cam.z)
    expect((400 - at.y) / at.z).toBeCloseTo((400 - cam.y) / cam.z)
    expect(zoomAt(cam, 100, 0, 0, range).z).toBe(1.6)
    expect(zoomAt(cam, 0.0001, 0, 0, range).z).toBe(range[0])
  })

  it('stops panning before the canvas leaves the screen', () => {
    const lost = clampPan({ x: -99999, y: 99999, z: 1 }, bounds, vp)
    expect((bounds.x + bounds.w) * lost.z + lost.x).toBeGreaterThanOrEqual(160)
    expect(bounds.y * lost.z + lost.y).toBeLessThanOrEqual(vp.h - 160)
  })

  it('auto-pans faster the deeper the pointer is in the edge zone', () => {
    expect(edgeSpeed(500, 1000)).toBe(0)
    expect(edgeSpeed(40, 1000)).toBeLessThan(0)
    expect(Math.abs(edgeSpeed(10, 1000))).toBeGreaterThan(Math.abs(edgeSpeed(40, 1000)))
    expect(edgeSpeed(990, 1000)).toBeGreaterThan(edgeSpeed(960, 1000))
  })
})

describe('arriving', () => {
  const overlaps = (a: { x: number; y: number; w: number; h: number }, b: typeof a) =>
    a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h
  it.each([
    [1440, 844, 560, 520],
    [1440, 844, 560, 900],
    [1280, 744, 560, 620],
    [1280, 744, 560, 300],
  ])('never puts the minimap over the landing card (%i x %i, card %i x %i)', (w, h, lw, lh) => {
    const vp = { w, h }
    const landing = { x: 0, y: 0, w: lw, h: lh }
    const cam = arrivalCamera(landing, vp, 0.1)
    const onScreen = { x: cam.x, y: cam.y, w: lw * cam.z, h: lh * cam.z }
    expect(overlaps(onScreen, minimapBox(vp))).toBe(false)
    expect(cam.z).toBeLessThanOrEqual(1)
    expect(onScreen.y + onScreen.h).toBeLessThanOrEqual(h)
  })
})
