/**
 * The automatic layout of one layer's map: nobody moves nodes by hand.
 * Nodes are ranked left to right by the longest path of connections into
 * them (callers left of what they call); nodes with no connection go in a
 * last row under the middle. Deterministic: ties go by id.
 */
import type { LayerEdge } from '../api/types'

/** A map card's size and the gaps between them (the MAP object, full map). */
export const MAP_CARD_W = 220
export const MAP_CARD_H = 112
export const MAP_COL_GAP = 120
export const MAP_ROW_GAP = 48
/** Around the graph inside the MAP object: its body padding (40 + 40) and
 * its frame, plus the section's own sides (16 + 16). */
export const MAP_OBJECT_CHROME = 80 + 4 + 32

/** The width a layer's map needs at full size. */
export function mapGraphWidth(ids: number[], edges: LayerEdge[]): number {
  const { cols } = mapLayout(ids, edges)
  return cols * MAP_CARD_W + Math.max(0, cols - 1) * MAP_COL_GAP
}

export interface MapPos {
  id: number
  col: number
  row: number
}

export function mapLayout(ids: number[], edges: LayerEdge[]): { pos: Map<number, MapPos>; cols: number; rows: number } {
  const nodes = [...ids].sort((a, b) => a - b)
  const known = new Set(nodes)
  const inEdges = new Map<number, number[]>()
  const linked = new Set<number>()
  for (const e of edges) {
    if (!known.has(e.from) || !known.has(e.to) || e.from === e.to) continue
    inEdges.set(e.to, [...(inEdges.get(e.to) ?? []), e.from])
    linked.add(e.from)
    linked.add(e.to)
  }
  const rank = new Map<number, number>()
  const visiting = new Set<number>()
  const rankOf = (n: number): number => {
    if (rank.has(n)) return rank.get(n)!
    if (visiting.has(n)) return 0 // a cycle: cut it here
    visiting.add(n)
    const r = Math.max(-1, ...(inEdges.get(n) ?? []).map(rankOf)) + 1
    visiting.delete(n)
    rank.set(n, r)
    return r
  }
  nodes.filter((n) => linked.has(n)).forEach(rankOf)
  const cols = Math.max(1, ...[...rank.values()].map((r) => r + 1))
  const byCol = new Map<number, number[]>()
  for (const n of nodes.filter((n) => linked.has(n))) byCol.set(rank.get(n)!, [...(byCol.get(rank.get(n)!) ?? []), n])
  const pos = new Map<number, MapPos>()
  let rows = 0
  for (const [col, list] of byCol) {
    list.forEach((id, row) => pos.set(id, { id, col, row }))
    rows = Math.max(rows, list.length)
  }
  // Unconnected nodes: a last row, centred.
  const loose = nodes.filter((n) => !linked.has(n))
  const start = Math.max(0, Math.floor((cols - loose.length) / 2))
  loose.forEach((id, i) => pos.set(id, { id, col: Math.min(start + i, Math.max(cols, loose.length) - 1), row: rows }))
  return { pos, cols: Math.max(cols, loose.length), rows: rows + (loose.length ? 1 : 0) }
}
