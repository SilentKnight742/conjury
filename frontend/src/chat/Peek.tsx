/**
 * The centre peek (rules.md 8, reviewed on #18): a large card (520 wide)
 * with the object's real content: a file's code with the lines the thread
 * means highlighted, an issue's text, a test file's results, an
 * explanation's full answer. Show on canvas, Ask about it, Copy (lines,
 * link or command) and Close. Under it, one strip of chips for what it is
 * linked to, each labelled by its relation with a direction arrow; hover
 * previews, a click makes it the centre card, ← goes back. Every value from
 * GitHub or the agent is SafeText.
 */
import { useState } from 'react'
import type { CanvasObject, RelatedItem } from '../api/types'
import type { BlockContext } from '../blocks/blocks'
import { maker, rows, text, val } from '../blocks/fields'
import { Badge, SignalLine } from '../blocks/parts'
import { blockFor } from '../blocks/registry'
import { SafeText } from '../ui/SafeText'
import { hotLines } from './peekLines'

export interface PeekItem {
  object: CanvasObject
  canvas: { id: number; title: string } | null
  section: string | null
  n: number | null
  related: RelatedItem[]
}

/** What Copy copies, and what the button says. */
function copyOf(o: CanvasObject): { label: string; value: string } | null {
  const f = o.fields
  if (o.block === 'command') return { label: 'Copy command', value: text(f, 'detail', 'code') }
  if (text(f, 'excerpt') || o.block === 'code' || o.block === 'codefile')
    return { label: 'Copy lines', value: text(f, 'excerpt', 'code') }
  if (text(f, 'url')) return { label: 'Copy link', value: text(f, 'url') }
  if (o.block === 'explanation') return { label: 'Copy text', value: `${text(f, 'question')}\n${text(f, 'answer')}` }
  return null
}

function Code({ code, start, hot }: { code: string; start: number; hot: Set<number> }) {
  return (
    <pre className="cj-code is-file is-peek">
      {code.split('\n').slice(0, 30).map((l, i) => {
        const n = start + i
        return (
          <span key={i} className={`cj-codeline${hot.has(n) ? ' is-hot' : ''}`}>
            <span className="cj-lineno">{n}</span>
            {l || ' '}
            {'\n'}
          </span>
        )
      })}
    </pre>
  )
}

function Content({ o, ctx }: { o: CanvasObject; ctx: BlockContext }) {
  const f = o.fields
  if (o.block === 'file') {
    const name = text(f, 'name', 'title', 'path')
    const excerpt = text(f, 'excerpt')
    const start = Number(val(f, 'excerpt_start') ?? 1)
    const results = rows(f, 'results')
    return (
      <>
        <div className="cj-head">
          <Badge>{text(f, 'kind', 'language') || 'file'}</Badge>
          <span className="cj-title is-mono"><SafeText text={text(f, 'path') || name} /></span>
          {excerpt && <span className="cj-meta">lines {start}–{start + excerpt.split('\n').length - 1}</span>}
        </div>
        <SignalLine signal={o.signal} />
        <p className="cj-peek-text"><SafeText text={text(f, 'role', 'summary')} /></p>
        {excerpt && <Code code={excerpt} start={start} hot={hotLines(text(f, 'hot_lines'), val(f, 'hot_line'))} />}
        {results.length > 0 && (
          <>
            <div className="cj-caps cj-peek-label">Latest results</div>
            <ul className="cj-rows is-results">
              {results.map((r, i) => {
                const [result, note] = r.value.split(' · ')
                const tone = /fail/i.test(r.value) ? 'fail' : /flaky|watch/i.test(r.value) ? 'watch' : null
                return (
                  <li key={i}>
                    <span>
                      {tone ? <span className={`cj-glyph is-${tone} cj-rowglyph`} aria-hidden="true" /> : <span className="cj-check">✓</span>}
                      <SafeText text={r.label} />
                    </span>
                    <span className="cj-rowval"><SafeText text={[result, note].filter(Boolean).join(' · ')} /></span>
                  </li>
                )
              })}
            </ul>
          </>
        )}
      </>
    )
  }
  if (o.block === 'issue') {
    return (
      <>
        <div className="cj-head">
          <Badge>#{String(val(f, 'number') ?? '')}</Badge>
          <span className="cj-title is-large"><SafeText text={text(f, 'title')} /></span>
        </div>
        <SignalLine signal={o.signal} />
        {text(f, 'byline', 'labels', 'state') && <div className="cj-meta-left"><SafeText text={text(f, 'byline') || [text(f, 'state'), text(f, 'labels')].filter(Boolean).join(' · ')} /></div>}
        <p className="cj-peek-text"><SafeText text={text(f, 'summary', 'relation')} /></p>
        {text(f, 'maintainer_reply') && (
          <blockquote className="cj-peek-quote">
            <SafeText text={text(f, 'maintainer_reply')} />
            {text(f, 'maintainer') && <span className="cj-meta-left"> · <SafeText text={text(f, 'maintainer')} /></span>}
          </blockquote>
        )}
        {text(f, 'url') && <p className="cj-peek-link"><SafeText text={text(f, 'url')} /></p>}
      </>
    )
  }
  if (o.block === 'explanation') {
    return (
      <>
        <div className="cj-head">
          <Badge filled>?</Badge>
          <span className="cj-title is-large"><SafeText text={text(f, 'question')} /></span>
        </div>
        <p className="cj-peek-text"><SafeText text={text(f, 'answer')} /></p>
        <div className="cj-footer"><SafeText text={o.made_by ? maker(o.made_by) : ''} /></div>
      </>
    )
  }
  // Every other block draws itself, unclamped.
  const Block = blockFor(o.block).render
  return (
    <div className="cj-peek-block">
      <Block obj={o} ctx={ctx} />
    </div>
  )
}

function nameOf(o: CanvasObject): string {
  const f = o.fields
  const n = val(f, 'number')
  return (n !== undefined ? `#${n} ` : '') + (text(f, 'name', 'title', 'question', 'handle', 'what', 'path') || o.block)
}

export function Peek({
  item,
  canBack,
  here,
  ctx,
  side,
  onBack,
  onOpen,
  onShow,
  onAsk,
  onClose,
}: {
  item: PeekItem
  canBack: boolean
  here: number
  ctx: BlockContext
  /** The wing it came from: the thread docks on the other side. */
  side: 'left' | 'right'
  onBack: () => void
  onOpen: (r: RelatedItem) => void
  onShow: () => void
  onAsk: () => void
  onClose: () => void
}) {
  const [preview, setPreview] = useState<number | null>(null)
  const [copied, setCopied] = useState(false)
  const o = item.object
  const copy = copyOf(o)
  const where = item.canvas ? (item.canvas.id === here ? 'on this canvas' : `in ${item.canvas.title}`) : 'not on a canvas'
  return (
    <div className={`cj-peek is-from-${side}`} role="dialog" aria-label={nameOf(o)}>
      <div className="cj-peek-head">
        {canBack && (
          <button type="button" className="cj-iconbtn" aria-label="Back" onClick={onBack}>
            ←
          </button>
        )}
        {item.n !== null && <span className="cj-wingnum is-inline">{item.n}</span>}
        <span className="cj-meta-left">
          <SafeText text={where} />
          {item.section ? <> · <SafeText text={item.section} /></> : null}
        </span>
        <button type="button" className="cj-iconbtn cj-peek-close" aria-label="Close" onClick={onClose}>
          ×
        </button>
      </div>
      <div className="cj-peek-card">
        <Content o={o} ctx={ctx} />
        <div className="cj-peek-actions">
          <button type="button" className="cj-btn is-small" disabled={!item.canvas || o.id < 0} onClick={onShow}>
            Show on canvas
          </button>
          <button type="button" className="cj-btn is-small" onClick={onAsk}>
            Ask about it
          </button>
          {copy && (
            <button
              type="button"
              className="cj-btn is-small"
              onClick={() => void navigator.clipboard?.writeText(copy.value).then(() => setCopied(true), () => undefined)}
            >
              {copied ? 'Copied' : copy.label}
            </button>
          )}
        </div>
      </div>
      {item.related.length > 0 && (
        <div className="cj-related" aria-label="Linked to">
          {item.related.map((r, i) => (
            <span key={`${r.object.id}-${i}`} className="cj-relwrap" onPointerEnter={() => setPreview(i)} onPointerLeave={() => setPreview(null)}>
              <button type="button" className="cj-relchip" onClick={() => onOpen(r)}>
                <span className="cj-relarrow" aria-hidden="true">{r.arrow}</span>
                <span className="cj-relkind"><SafeText text={r.relation} /></span>
                <span className="cj-relname"><SafeText text={nameOf(r.object)} /></span>
              </button>
              {preview === i && (
                <span className="cj-relpreview" role="tooltip">
                  <strong><SafeText text={nameOf(r.object)} /></strong>
                  <span>
                    <SafeText text={text(r.object.fields, 'role', 'summary', 'relation', 'answer', 'description').split('\n')[0]} />
                  </span>
                  {r.label && <span className="cj-meta-left"><SafeText text={r.label} /></span>}
                </span>
              )}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
