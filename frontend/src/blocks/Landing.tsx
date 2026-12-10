/**
 * The landing card ("Start here"): the first thing on every canvas. What
 * this layer is, its core idea, how it's used, an index of its sections
 * (click to go there), the parts inside, and for a layer not read yet or an
 * empty one, what to do.
 */
import { forwardRef } from 'react'
import type { CanvasSection, Landing } from '../api/types'
import { SafeText } from '../ui/SafeText'
import { Glyph } from './parts'

export interface LandingProps {
  landing: Landing
  sections: CanvasSection[]
  connected: boolean
  onIndex: (section: number) => void
  onPart: (node: number) => void
  onCta: (kind: 'read' | 'ask') => void
}

export const LandingCard = forwardRef<HTMLDivElement, LandingProps>(function LandingCard(
  { landing, sections, connected, onIndex, onPart, onCta },
  ref,
) {
  const signal = new Map(sections.map((s) => [s.id, s.signal?.tone ?? null]))
  const n = landing.index.length
  const [ctaVerb, ...ctaRest] = (landing.cta?.text ?? '').split(' · ')
  return (
    <div ref={ref} className="cj-landing" aria-label={`Start here: ${landing.title}`}>
      <div className="cj-landing-top">
        <span className="cj-start">START HERE</span>
        <span className="cj-path">
          {landing.path.map((p, i) => (
            <span key={i}>
              {i > 0 && <span className="cj-path-sep"> › </span>}
              <SafeText text={p} />
            </span>
          ))}
        </span>
      </div>
      <h1 className="cj-landing-title">
        <SafeText text={landing.title} />
      </h1>
      {landing.purpose && (
        <p className="cj-landing-purpose">
          <SafeText text={landing.purpose.value} />
        </p>
      )}
      {(landing.core_idea || landing.how_used) && (
        <div className="cj-landing-two">
          <div>
            <div className="cj-caps">Core idea</div>
            <p><SafeText text={landing.core_idea?.value ?? ''} /></p>
          </div>
          <div>
            <div className="cj-caps">How it’s used</div>
            <p><SafeText text={landing.how_used?.value ?? ''} /></p>
          </div>
        </div>
      )}
      {landing.cta && (
        <div className="cj-landing-cta">
          <button
            type="button"
            className="cj-btn is-ink"
            disabled={!connected}
            title={connected ? undefined : 'Connect Claude Code first'}
            onPointerDown={(e) => e.stopPropagation()}
            onClick={() => onCta(landing.cta!.kind)}
          >
            <SafeText text={ctaVerb} />
          </button>
          <span className="cj-meta-left">
            {landing.cta.kind === 'ask' ? 'or Backspace to go up' : <SafeText text={ctaRest.join(' · ')} />}
          </span>
        </div>
      )}
      {n > 0 && (
        <>
          <div className="cj-caps cj-landing-label">
            On this canvas · {n} {n === 1 ? 'section' : 'sections'} · click to go there
          </div>
          <ul className="cj-index">
            {landing.index.map((row) => {
              const tone = signal.get(row.section)
              return (
                <li key={row.section}>
                  <button type="button" onPointerDown={(e) => e.stopPropagation()} onClick={() => onIndex(row.section)}>
                    {tone ? <Glyph tone={tone} /> : <span className="cj-glyph is-quiet" aria-hidden="true" />}
                    <span className="cj-index-name"><SafeText text={row.title} /></span>
                    <span className="cj-index-count">{row.count}</span>
                    <span aria-hidden="true">→</span>
                  </button>
                </li>
              )
            })}
          </ul>
        </>
      )}
      {landing.parts.length > 0 && (
        <>
          <div className="cj-caps cj-landing-label">
            Inside · {landing.parts.length} {landing.parts.length === 1 ? 'part' : 'parts'}, on the canvas next to what they touch
          </div>
          <div className="cj-parts">
            {landing.parts.map((p) => (
              <button key={p.id} type="button" className="cj-chip" onPointerDown={(e) => e.stopPropagation()} onClick={() => onPart(p.id)}>
                <span className="cj-node-icon" aria-hidden="true" />
                <SafeText text={p.title} />
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  )
})
