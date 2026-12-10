/**
 * The General thread (rules.md section 8): messages with a small layer tag
 * each; numbered markers in replies pair with the wing cards, which fly out
 * from the objects the thread refers to and stack as "+N earlier". Clicking
 * a wing card peeks it in the centre; the thread and the dock dock together
 * on the other side. Every value from the agent or GitHub is SafeText.
 */
import { Fragment, type CSSProperties, type ReactNode } from 'react'
import type { ThreadMessage, ThreadRef } from '../api/types'
import { WING_LATEST } from './wings'
import type { BlockContext } from '../blocks/blocks'
import { blockFor } from '../blocks/registry'
import { Icon } from '../frame/icons'
import { actorKind } from '../lib/format'
import { SafeText } from '../ui/SafeText'

/** "[2]" in a reply is its own second ref: shown as that ref's number. */
function Markers({ text, refs, hover, onHover }: { text: string; refs: ThreadRef[]; hover: number | null; onHover: (n: number | null) => void }) {
  const parts: ReactNode[] = []
  let at = 0
  for (const m of text.matchAll(/\[(\d{1,2})\]/g)) {
    const ref = refs[Number(m[1]) - 1]
    if (!ref) continue
    if (m.index! > at) parts.push(<SafeText key={at} text={text.slice(at, m.index)} />)
    parts.push(
      <span
        key={`m${m.index}`}
        className={`cj-marker${hover === ref.n ? ' is-hover' : ''}`}
        onPointerEnter={() => onHover(ref.n)}
        onPointerLeave={() => onHover(null)}
      >
        {ref.n}
      </span>,
    )
    at = m.index! + m[0].length
  }
  if (at < text.length) parts.push(<SafeText key={at} text={text.slice(at)} />)
  return <>{parts}</>
}

export function ThreadColumn({
  messages,
  hover,
  onHover,
  onOpenWidget,
  onChangeWidget,
}: {
  messages: ThreadMessage[]
  hover: number | null
  onHover: (n: number | null) => void
  onOpenWidget: (id: number) => void
  onChangeWidget: (title: string) => void
}) {
  return (
    <div className="cj-thread" role="log" aria-label="General thread">
      {messages.map((m) => {
        const mine = actorKind(m.author) === 'user'
        return (
          <div key={m.id} className={`cj-msg${mine ? ' is-mine' : ''}${m.kind === 'action' ? ' is-action' : ''}`}>
            <div className="cj-msg-body">
              <Markers text={String(m.text.value ?? '')} refs={m.refs} hover={hover} onHover={onHover} />
              {mine && m.refs.length > 0 && (
                <span className="cj-msg-attached">
                  {m.refs.map((r) => (
                    <span key={r.n} className="cj-marker">{r.n}</span>
                  ))}
                </span>
              )}
            </div>
            {m.card?.type === 'widget' && (
              <div className="cj-msgcard">
                <div className="cj-msgcard-head">
                  <span className="cj-flyout-icon is-small"><Icon name={m.card.icon} /></span>
                  <strong><SafeText text={m.card.title} /></strong>
                  <span className="cj-meta">new widget · on the right rail</span>
                </div>
                {m.card.made_from.length > 0 && (
                  <div className="cj-msgcard-line">
                    <span className="cj-caps">Made from tested blocks</span> <SafeText text={m.card.made_from.join(' · ')} />
                  </div>
                )}
                {m.card.overlay && (
                  <div className="cj-msgcard-line">
                    <span className="cj-caps">Output</span> the flyout · tags on files
                  </div>
                )}
                <div className="cj-msgcard-actions">
                  <button type="button" className="cj-btn is-small is-ink" onClick={() => onOpenWidget((m.card as { id: number }).id)}>
                    Open it
                  </button>
                  <button type="button" className="cj-btn is-small" onClick={() => onChangeWidget((m.card as { title: string }).title)}>
                    Change it
                  </button>
                </div>
              </div>
            )}
            {m.card?.type === 'gap' && (
              <div className="cj-msgcard is-gap">
                <div className="cj-msgcard-head">
                  <strong>Not possible yet</strong>
                  <span className="cj-meta">no tested block</span>
                </div>
                <div className="cj-msgcard-line">
                  <span className="cj-caps">Missing</span> <SafeText text={m.card.asked_for ?? ''} /> ({m.card.missing})
                </div>
                {m.card.did_instead && (
                  <div className="cj-msgcard-line">
                    <span className="cj-caps">Instead</span> <SafeText text={m.card.did_instead} />
                  </div>
                )}
              </div>
            )}
            <span className="cj-layertag">
              <span className="cj-node-icon" aria-hidden="true" />
              <SafeText text={m.layer.title} />
            </span>
          </div>
        )
      })}
      {!messages.length && <p className="cj-meta-left">No messages yet. Ask about this layer below.</p>}
    </div>
  )
}

export interface WingFrom {
  /** Where the card's object is on screen (its centre), to fly from. */
  x: number
  y: number
}

export function Wing({
  side,
  refs,
  here,
  hover,
  peek,
  ctx,
  from,
  slot,
  onHover,
  onPeek,
}: {
  side: 'left' | 'right'
  refs: ThreadRef[]
  here: number
  hover: number | null
  peek: number | null
  ctx: BlockContext
  from: (ref: ThreadRef) => WingFrom
  slot: (i: number) => WingFrom
  onHover: (n: number | null) => void
  onPeek: (n: number) => void
}) {
  const shown = refs.slice(-WING_LATEST)
  const earlier = refs.length - shown.length
  return (
    <div className={`cj-wing is-${side}`} aria-label={`${side} wing`}>
      {earlier > 0 && <div className="cj-wing-earlier">+{earlier} earlier</div>}
      {shown.map((r, i) => {
        const Block = blockFor(r.object.block).render
        const f = from(r)
        const s = slot(i)
        const style = { '--fx': `${f.x - s.x}px`, '--fy': `${f.y - s.y}px`, animationDelay: `${i * 40}ms` } as CSSProperties
        return (
          <button
            key={r.object.id}
            type="button"
            className={`cj-wingcard${hover === r.n ? ' is-hover' : ''}${peek === r.n ? ' is-peeked' : ''}`}
            style={style}
            onPointerEnter={() => onHover(r.n)}
            onPointerLeave={() => onHover(null)}
            onClick={() => onPeek(r.n)}
          >
            <span className="cj-wingnum">{r.n}</span>
            {r.canvas.id !== here && (
              <span className="cj-wingwhere">
                in <SafeText text={r.canvas.title} />
                {r.section ? <> · <SafeText text={r.section} /></> : null}
              </span>
            )}
            <span className={`cj-wingbody cj-obj is-${blockFor(r.object.block).frame ?? 'card'}`}>
              <Block obj={r.object} ctx={ctx} />
            </span>
          </button>
        )
      })}
    </div>
  )
}

export function Peek({
  ref_,
  here,
  ctx,
  side,
  onShow,
  onAsk,
  onClose,
}: {
  ref_: ThreadRef
  here: number
  ctx: BlockContext
  /** The wing it came from: the thread docks on the other side. */
  side: 'left' | 'right' | null
  onShow: () => void
  onAsk: () => void
  onClose: () => void
}) {
  const Block = blockFor(ref_.object.block).render
  return (
    <div className={`cj-peek is-from-${side ?? 'right'}`} role="dialog" aria-label={`Card ${ref_.n}`}>
      <div className="cj-peek-head">
        <span className="cj-wingnum">{ref_.n}</span>
        <span className="cj-meta-left">
          {ref_.canvas.id === here ? 'on this canvas' : <>in <SafeText text={ref_.canvas.title} /></>}
          {ref_.section ? <> · <SafeText text={ref_.section} /></> : null}
        </span>
        <span className="cj-peek-actions">
          <button type="button" className="cj-btn is-small" onClick={onShow}>
            Show on canvas
          </button>
          <button type="button" className="cj-btn is-small" onClick={onAsk}>
            Ask about it
          </button>
          <button type="button" className="cj-iconbtn" aria-label="Close" onClick={onClose}>
            ×
          </button>
        </span>
      </div>
      <div className={`cj-peek-body cj-obj is-${blockFor(ref_.object.block).frame ?? 'card'}`}>
        <Block obj={ref_.object} ctx={ctx} />
      </div>
    </div>
  )
}

/** The dock's thread chip list: General, and what comes with tasks. */
export function Switcher({ onPick }: { onPick: () => void }) {
  return (
    <div className="cj-switcher" role="menu" aria-label="Threads">
      <div className="cj-caps">Open</div>
      <button type="button" role="menuitem" className="is-current" onClick={onPick}>
        <Icon name="chat" /> General
      </button>
      <div className="cj-caps">Closed</div>
      <span className="cj-meta-left">none yet</span>
      <Fragment>
        <button type="button" role="menuitem" disabled title="Threads per task come with tasks">
          + New thread <span className="cj-meta">with tasks</span>
        </button>
      </Fragment>
    </div>
  )
}
