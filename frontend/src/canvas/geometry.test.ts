import { describe, expect, it } from 'vitest'
import { cardHeight, freeSpot, overlaps, previewRect, snap } from './geometry'

describe('canvas geometry', () => {
  it('sizes cards by their signals', () => {
    expect(cardHeight(1, false)).toBe(96)
    expect(cardHeight(2, false)).toBe(140)
    expect(cardHeight(0, true)).toBe(96)
    expect(cardHeight(0, false)).toBe(64)
  })

  it('snaps to the grid and finds the nearest free spot', () => {
    expect(snap(29)).toBe(20)
    expect(snap(31)).toBe(40)
    const taken = [{ x: 0, y: 0, w: 300, h: 96 }]
    const spot = freeSpot({ x: 10, y: 10, w: 300, h: 96 }, taken)
    expect(overlaps(spot, taken[0])).toBe(false)
    expect(spot.x % 20).toBe(0)
    expect(spot.y % 20).toBe(0)
  })

  it('grows the preview around the card, clamped inside the canvas', () => {
    expect(previewRect({ x: 1040, y: 300, w: 300, h: 96 }, { w: 1440, h: 844 })).toEqual({ x: 820, y: 20, w: 600, h: 700 })
    expect(previewRect({ x: 0, y: 0, w: 300, h: 96 }, { w: 1440, h: 844 })).toEqual({ x: 20, y: 20, w: 600, h: 700 })
    expect(previewRect({ x: 400, y: 300, w: 300, h: 96 }, { w: 800, h: 500 }).h).toBe(460)
  })
})
