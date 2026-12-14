import type { LayerCanvas } from '../api/types'

/** The header's line. It counts sections the way the landing card's index
 * does (the Map's section included), so the two always agree. */
export function summaryLine(c: LayerCanvas, repo: string | undefined, isRoot: boolean): string {
  const lasting = c.sections.filter((s) => !s.temporary && !s.fog)
  const objects = lasting.reduce((n, s) => n + s.objects.length, 0)
  const sections = c.landing?.index?.length ?? lasting.length
  const name = isRoot && repo ? repo.replace(/^https?:\/\/github\.com\//, '').replace(/\/$/, '') : c.node.title
  let line = `${name} · ${sections} ${sections === 1 ? 'section' : 'sections'}, ${objects} ${objects === 1 ? 'object' : 'objects'}`
  const noun = c.nodes.length && c.nodes.every((n) => n.kind === 'code.area') ? 'area' : 'part'
  if (c.nodes.length) line += `, ${c.nodes.length} ${noun}${c.nodes.length === 1 ? '' : 's'} to go into`
  return line
}

