/** A child layer's card on its parent's canvas (248 x 112): Go in ›. */
import type { CanvasNodeCard } from '../api/types'
import { SafeText } from '../ui/SafeText'
import { countLine } from './fields'
import { BadgePill } from './MapCards'

export function NodeCard({ card, onEnter }: { card: CanvasNodeCard; onEnter: (id: number) => void }) {
  const contents = card.contents.join(', ')
  const summary = card.summary?.value ? String(card.summary.value) : ''
  return (
    <div className={`cj-nodecard${card.signal === 'fail' ? ' has-signal' : ''}`} data-node={card.id}>
      <div className="cj-nodecard-head">
        <span className="cj-node-icon" aria-hidden="true" />
        <span className="cj-nodecard-name"><SafeText text={card.title} /></span>
        <span className="cj-meta">{countLine(card)}</span>
      </div>
      <div className="cj-nodecard-badges">
        {card.badges.slice(0, 2).map((b, i) => (
          <BadgePill key={i} b={b} />
        ))}
      </div>
      {summary && (
        <span className={`cj-nodecard-summary${card.badges.length ? ' is-one-line' : ''}`}>
          <SafeText text={summary} />
        </span>
      )}
      <div className="cj-nodecard-foot">
        <span className="cj-nodecard-contents"><SafeText text={contents} /></span>
        <button type="button" className="cj-goin" onPointerDown={(e) => e.stopPropagation()} onClick={() => onEnter(card.id)}>
          Go in ›
        </button>
      </div>
    </div>
  )
}
