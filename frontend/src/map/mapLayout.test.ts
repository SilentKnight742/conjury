/** The width a layer's map needs, so its section can be made that wide. */
import { describe, expect, it } from 'vitest'
import { MAP_CARD_W, MAP_COL_GAP, mapGraphWidth } from './mapLayout'

describe('mapGraphWidth', () => {
  it('is one card per column plus the gaps (run 2: a chain of six areas)', () => {
    const edges = [1, 2, 3, 4, 5].map((i) => ({ from: i, to: i + 1, kind: 'uses', style: 'solid', label: null, tainted: false }))
    expect(mapGraphWidth([1, 2, 3, 4, 5, 6], edges)).toBe(6 * MAP_CARD_W + 5 * MAP_COL_GAP)
    expect(mapGraphWidth([1], [])).toBe(MAP_CARD_W)
  })
})
