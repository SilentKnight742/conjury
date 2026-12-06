/** Plain http(s) URLs in text, for SafeText. */

const URL_RE = /https?:\/\/[^\s<>"'`]+[^\s<>"'`.,;:!?)\]]/g

export function splitLinks(text: string): ({ text: string } | { url: string })[] {
  const out: ({ text: string } | { url: string })[] = []
  let at = 0
  for (const m of text.matchAll(URL_RE)) {
    if (m.index! > at) out.push({ text: text.slice(at, m.index) })
    out.push({ url: m[0] })
    at = m.index! + m[0].length
  }
  if (at < text.length) out.push({ text: text.slice(at) })
  return out
}
