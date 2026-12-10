import type { LayerCanvas } from '../api/types'
import { blockFor } from '../blocks/registry'
import { layout as computeLayout, type Layout } from '../canvas/layout'

/** A layer's layout before anything is measured: blocks.md's estimates. */
export function estimatedLayout(c: LayerCanvas, gap: number): Layout {
  const heights = new Map<number, number>()
  for (const s of c.sections) for (const o of s.objects) heights.set(o.id, blockFor(o.block).estimate(o))
  return computeLayout({
    landing: { w: 560, h: 520 },
    sections: c.sections.filter((s) => !s.temporary).map((s) => ({ ...s, objects: s.objects.map((o) => o.id) })),
    nodes: c.nodes.filter((n) => n.placed),
    heights,
    fallback: 90,
    gap,
  })
}
