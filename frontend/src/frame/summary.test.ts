/** The header and the landing card count the same sections (run 2: 5 vs 6). */
import { describe, expect, it } from 'vitest'
import type { LayerCanvas } from '../api/types'
import { summaryLine } from './summary'

const section = (id: number, n: number, extra: object = {}) => ({
  id, title: `S${id}`, sub: null, width: 1100, columns: 3, after: null, x: null, y: null, w: null, h: null,
  temporary: false, widget: null, fog: false, signal: null, objects: Array.from({ length: n }, () => ({})), ...extra,
})

describe('the header line', () => {
  it('counts sections as the landing index does, the Map included', () => {
    const c = {
      node: { title: 'itsdangerous' },
      sections: [section(1, 1), section(2, 4), section(3, 5), section(4, 4), section(5, 3), section(6, 1), section(7, 2, { temporary: true })],
      landing: { index: [1, 2, 3, 4, 5, 6].map((s) => ({ section: s, title: `S${s}`, count: 1 })) },
      nodes: [1, 2, 3].map((id) => ({ id, kind: 'code.area' })),
    } as unknown as LayerCanvas
    expect(summaryLine(c, 'https://github.com/pallets/itsdangerous', true)).toBe(
      'pallets/itsdangerous · 6 sections, 18 objects, 3 areas to go into',
    )
  })
})
