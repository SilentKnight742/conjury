/**
 * Map cards and their connections: the root's MAP object and the full
 * map's Map tab draw the same thing (blocks.md section 3, "Map card").
 */
import { useState } from 'react'
import type { Badge, LayerCard, LayerEdge } from '../api/types'
import { MAP_CARD_H, MAP_CARD_W, MAP_COL_GAP, MAP_ROW_GAP, mapLayout } from '../map/mapLayout'
import { SafeText } from '../ui/SafeText'
import { countLine } from './fields'

const SEV_TONE: Record<string, string> = { act_now: 'fail', needs_you: 'needs', watch: 'watch', changed: 'changed' }
const CARD_W = MAP_CARD_W
const CARD_H = MAP_CARD_H
const COL_GAP = MAP_COL_GAP
const ROW_GAP = MAP_ROW_GAP
const MIN_SCALE = 0.75

export function BadgePill({ b }: { b: Badge }) {
  const tone = SEV_TONE[b.tone] ?? (b.tone === 'asked' ? 'asked' : 'changed')
  return (
    <span className={`cj-pill is-${tone}`}>
      {tone === 'asked' ? <span className="cj-ring-dot" aria-hidden="true" /> : <span className={`cj-glyph is-${tone}`} aria-hidden="true" />}
      <SafeText text={b.label} />
    </span>
  )
}

export function MapCard({ card, onOpen, current }: { card: LayerCard; onOpen?: (id: number) => void; current?: boolean }) {
  const tone = card.signal ? SEV_TONE[card.signal] : null
  const inside = card.inside.count
    ? `${card.inside.count} ${card.inside.label ?? 'parts'} inside`
    : card.contents?.length
      ? card.contents.join(', ')
      : ''
  return (
    <button
      type="button"
      className={`cj-mapcard${tone && tone !== 'changed' ? ' has-signal' : ''}${current ? ' is-current' : ''}`}
      onClick={() => onOpen?.(card.id)}
      aria-label={`${card.title}${card.count !== null ? `, ${countLine(card)}` : ''}`}
    >
      <span className="cj-mapcard-head">
        {tone && <span className={`cj-glyph is-${tone}`} aria-hidden="true" />}
        <span className="cj-mapcard-name"><SafeText text={card.title} /></span>
        <span className="cj-meta">{countLine(card)}</span>
      </span>
      {card.badges.slice(0, 2).map((b, i) => (
        <BadgePill key={i} b={b} />
      ))}
      {card.summary?.value ? (
        <span className={`cj-nodecard-summary${card.badges.length ? ' is-one-line' : ''}`}>
          <SafeText text={String(card.summary.value)} />
        </span>
      ) : null}
      {inside && <span className="cj-mapcard-inside"><SafeText text={inside} /></span>}
    </button>
  )
}

/** Cards laid out automatically, with labelled connections between them. */
export function MapGraph({
  cards,
  edges,
  onOpen,
  current,
  maxWidth,
}: {
  cards: LayerCard[]
  edges: LayerEdge[]
  onOpen?: (id: number) => void
  current?: number
  /** Scale down (never up) to fit this width: the MAP object on a canvas. */
  maxWidth?: number
}) {
  const [hover, setHover] = useState<number | null>(null)
  const { pos, cols, rows } = mapLayout(cards.map((c) => c.id), edges)
  const at = (id: number) => {
    const p = pos.get(id)!
    return { x: p.col * (CARD_W + COL_GAP), y: p.row * (CARD_H + ROW_GAP) }
  }
  const w = cols * CARD_W + (cols - 1) * COL_GAP
  const h = rows * CARD_H + Math.max(0, rows - 1) * ROW_GAP
  // Down to MIN_SCALE so cards stay readable; past that the MAP scrolls
  // sideways inside its object rather than cutting a card off.
  const scale = maxWidth && maxWidth > 0 && w > maxWidth ? Math.max(MIN_SCALE, maxWidth / w) : 1
  return (
    <div className="cj-mapfit" style={{ width: w * scale, height: h * scale }}>
    <div className="cj-mapgraph" style={{ width: w, height: h, transform: scale < 1 ? `scale(${scale})` : undefined, transformOrigin: '0 0' }}>
      <svg className="cj-mapedges" width={w} height={h} aria-hidden="true">
        {edges
          .filter((e) => pos.has(e.from) && pos.has(e.to))
          .map((e, i) => {
            const a = at(e.from)
            const b = at(e.to)
            const forward = b.x > a.x
            const x1 = forward ? a.x + CARD_W : a.x + CARD_W / 2
            const y1 = forward ? a.y + CARD_H / 2 : a.y + (b.y > a.y ? CARD_H : 0)
            const x2 = forward ? b.x : b.x + CARD_W / 2
            const y2 = forward ? b.y + CARD_H / 2 : b.y + (b.y > a.y ? 0 : CARD_H)
            const mx = (x1 + x2) / 2
            const d = forward ? `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2 - 6},${y2}` : `M${x1},${y1} L${x2},${y2}`
            const lit = hover === null || hover === e.from || hover === e.to
            return (
              <g key={i} className={`cj-mapedge is-${e.style}${lit ? '' : ' is-faded'}${hover !== null && lit ? ' is-lit' : ''}`}>
                <path d={d} markerEnd="url(#cj-arrow)" />
                {e.label && (
                  <text x={mx} y={(y1 + y2) / 2 - 6} textAnchor="middle">
                    {e.label}
                  </text>
                )}
              </g>
            )
          })}
        <defs>
          <marker id="cj-arrow" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10" fill="none" stroke="currentColor" strokeWidth="1.6" />
          </marker>
        </defs>
      </svg>
      {cards.map((c) => {
        const p = at(c.id)
        return (
          <div key={c.id} className="cj-mapslot" style={{ left: p.x, top: p.y, width: CARD_W }} onPointerEnter={() => setHover(c.id)} onPointerLeave={() => setHover(null)}>
            <MapCard card={c} onOpen={onOpen} current={current === c.id} />
          </div>
        )
      })}
    </div>
    </div>
  )
}
