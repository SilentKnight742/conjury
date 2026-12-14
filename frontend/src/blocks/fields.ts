/** Reading a block's fields, and the small rules every block shares. */
import type { CanvasObject, Fields } from '../api/types'

export function val(fields: Fields, slot: string): unknown {
  const v = fields[slot]?.value
  return v === null || v === undefined ? undefined : v
}

export function text(fields: Fields, ...slots: string[]): string {
  for (const s of slots) {
    const v = val(fields, s)
    if (v !== undefined && v !== '') return String(v)
  }
  return ''
}

/** One line per item: "label · value". */
export function rows(fields: Fields, slot: string): { label: string; value: string }[] {
  return text(fields, slot)
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
    .slice(0, 24)
    .map((l) => {
      const i = l.lastIndexOf(' · ')
      return i > 0 ? { label: l.slice(0, i), value: l.slice(i + 3) } : { label: l, value: '' }
    })
}

/** Where a value came from: the mark the kernel gave it. */
export function marked(fields: Fields): string | undefined {
  return Object.values(fields).some((c) => c.mark === 'outside') ? 'outside' : undefined
}

export function timeAgo(ms: number, now: number): string {
  const s = Math.max(0, Math.round((now - ms) / 1000))
  if (s < 60) return 'just now'
  const m = Math.round(s / 60)
  if (m < 60) return `${m} min ago`
  const h = Math.round(m / 60)
  if (h < 24) return `${h} h ago`
  const d = Math.round(h / 24)
  return d === 1 ? 'yesterday' : `${d} d ago`
}

/** At most one ring: red wins over fresh (gray); the ink ring when selected. */
export function ringOf(obj: CanvasObject, selected: boolean): 'fail' | 'fresh' | 'ink' | null {
  if (obj.signal?.tone === 'fail') return 'fail'
  if (selected) return 'ink'
  if (obj.fresh) return 'fresh'
  return null
}

export function countLine(c: { count: number | null; count_unit: string | null }): string {
  // A zero says nothing on a card ("0 own tests", "0 areas"): leave it out.
  if (c.count === null || c.count === undefined || c.count === 0) return ''
  const unit = c.count_unit ?? 'files'
  return `${c.count} ${c.count === 1 ? unit.replace(/s$/, '') : unit}`
}

/** A footer's maker. Older objects carry a source ("self", "github:…") in
 * made_by by mistake: that says nothing about who made them, so they read
 * "Claude Code". */
export function maker(madeBy: string | null | undefined): string {
  const m = (madeBy ?? '').trim()
  const low = m.toLowerCase()
  if (!m || ['self', 'chat', 'user', 'agent', 'claude'].includes(low) || /^(github:|url:|local:|https?:)/.test(low)) return 'Claude Code'
  return m
}
