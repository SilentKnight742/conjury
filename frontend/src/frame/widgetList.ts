/** A widget's list: its records, filter chips and the filtered rows. */
import type { RailRecord, RailWidget } from '../api/types'

export const cell = (r: RailRecord, slot: string | undefined) => {
  if (!slot) return ''
  const v = r.cells[slot]?.value
  return v === null || v === undefined ? '' : String(v)
}
export const first = (r: RailRecord, ...slots: (string | undefined)[]) => {
  for (const s of slots) {
    const v = cell(r, s)
    if (v) return v
  }
  return ''
}
const values = (r: RailRecord, slot: string) =>
  cell(r, slot)
    .split(',')
    .map((v) => v.trim())
    .filter(Boolean)

/** Filter chips: All, then each value of the filter slot, most common first. */
export function chipsOf(w: RailWidget): { value: string | null; label: string; n: number }[] {
  const slot = w.config.filter
  const all = { value: null, label: 'All', n: w.records.length }
  if (!slot) return [all]
  const counts = new Map<string, number>()
  for (const r of w.records) for (const v of values(r, slot)) counts.set(v, (counts.get(v) ?? 0) + 1)
  const chips = [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, 3)
    .map(([value, n]) => ({ value, label: value, n }))
  return [all, ...chips]
}

export function filtered(w: RailWidget, value: string | null): RailRecord[] {
  if (value === null || !w.config.filter) return w.records
  return w.records.filter((r) => values(r, w.config.filter!).includes(value))
}
