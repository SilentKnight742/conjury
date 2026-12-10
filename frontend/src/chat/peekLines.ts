/** The lines a thread means in a file: "139-141", "41,43" or a single hot_line. */
export function hotLines(spec: string, single?: unknown): Set<number> {
  const out = new Set<number>()
  for (const part of spec.split(',')) {
    const m = part.trim().match(/^(\d{1,6})(?:\s*-\s*(\d{1,6}))?$/)
    if (!m) continue
    const a = Number(m[1])
    const b = m[2] ? Number(m[2]) : a
    for (let n = Math.min(a, b); n <= Math.max(a, b) && n - Math.min(a, b) < 200; n++) out.add(n)
  }
  if (typeof single === 'number') out.add(single)
  return out
}
