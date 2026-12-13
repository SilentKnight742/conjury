/**
 * The General thread (rules.md section 8): messages with a small layer tag
 * each; numbered markers in replies pair with the wing cards, which fly out
 * from the objects the thread refers to and stack as "+N earlier". Clicking
 * a wing card peeks it in the centre; the thread and the dock dock together
 * on the other side. Every value from the agent or GitHub is SafeText.
 */
import { Fragment, useLayoutEffect, useRef, type CSSProperties, type ReactNode } from 'react'
import type { ThreadMessage, ThreadRef } from '../api/types'
import type { BlockContext } from '../blocks/blocks'
import { blockFor } from '../blocks/registry'
import { Icon } from '../frame/icons'
import { actorKind } from '../lib/format'
import { SafeText } from '../ui/SafeText'
import { HandoffCardView, ScopeCardView, TaskCardView } from './TaskCards'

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
  space,
  messages,
  hover,
  onHover,
  onOpenWidget,
  onChangeWidget,
  current = null,
  onSelect,
}: {
  space: number
  messages: ThreadMessage[]
  hover: number | null
  onHover: (n: number | null) => void
  onOpenWidget: (id: number) => void
  onChangeWidget: (title: string) => void
  /** The message whose citations the wings show. */
  current?: number | null
  onSelect?: (id: number) => void
}) {
  // Opens at the latest message and follows new ones, unless you scrolled up
  // to read something earlier.
  const box = useRef<HTMLDivElement>(null)
  const pinned = useRef(true)
  const last = messages.length ? messages[messages.length - 1].id : null
  useLayoutEffect(() => {
    const el = box.current
    if (el && pinned.current) el.scrollTop = el.scrollHeight
  }, [last])
  return (
    <div
      ref={box}
      className="cj-thread"
      role="log"
      aria-label="General thread"
      onScroll={(e) => {
        const el = e.currentTarget
        pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24
      }}
    >
      {messages.map((m) => {
        const mine = actorKind(m.author) === 'user'
        const cites = m.refs.length > 0 && m.kind !== 'action'
        return (
          <div
            key={m.id}
            className={`cj-msg${mine ? ' is-mine' : ''}${m.kind === 'action' ? ' is-action' : ''}${cites && current === m.id ? ' is-current' : ''}${cites ? ' is-citing' : ''}`}
            aria-current={cites && current === m.id ? 'true' : undefined}
            onClick={cites && onSelect ? () => onSelect(m.id) : undefined}
          >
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
            {m.card?.type === 'task' && <TaskCardView card={m.card} space={space} />}
            {m.card?.type === 'scope' && <ScopeCardView card={m.card} space={space} />}
            {m.card?.type === 'handoff' && <HandoffCardView card={m.card} />}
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
  more = 0,
}: {
  side: 'left' | 'right'
  refs: ThreadRef[]
  /** Cited but not shown (past the wing limit). */
  more?: number
  here: number
  hover: number | null
  peek: number | null
  ctx: BlockContext
  from: (ref: ThreadRef) => WingFrom
  slot: (i: number) => WingFrom
  onHover: (n: number | null) => void
  onPeek: (n: number) => void
}) {
  const shown = refs
  return (
    <div className={`cj-wing is-${side}`} aria-label={`${side} wing`}>
      {more > 0 && <div className="cj-wing-earlier">+{more} more in this reply</div>}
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
