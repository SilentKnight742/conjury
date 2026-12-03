/**
 * Text from an agent or from GitHub, shown as text. Nothing in it is ever
 * parsed as HTML or markdown: tags, markdown images and the rest stay
 * visible characters, so nothing is fetched. A plain http(s) URL becomes a
 * link that shows the URL itself and opens without a referrer.
 */
import { Fragment } from 'react'
import { splitLinks } from './links'

export function SafeText({ text }: { text: unknown }) {
  const s = text === null || text === undefined ? '' : String(text)
  return (
    <>
      {splitLinks(s).map((part, i) =>
        'url' in part ? (
          <a key={i} href={part.url} target="_blank" rel="noopener noreferrer">
            {part.url}
          </a>
        ) : (
          <Fragment key={i}>{part.text}</Fragment>
        ),
      )}
    </>
  )
}

/** Text with one line per item (a card's bullets). */
export function Lines({ text }: { text: unknown }) {
  const lines = String(text ?? '')
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
  return (
    <ul className="lines">
      {lines.map((l, i) => (
        <li key={i}>
          <SafeText text={l} />
        </li>
      ))}
    </ul>
  )
}
