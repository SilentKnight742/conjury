/**
 * The parts every object shares (docs/design/blocks.md section 0): card,
 * head (kind badge, title, meta), one signal line, body, footer (which
 * widget made it), overlay tags and the rings. Every value from GitHub or
 * the agent goes through SafeText: no HTML, no images, links show their URL.
 */
import type { ReactNode } from 'react'
import type { CanvasObject, ObjSignal, Tone } from '../api/types'
import { SafeText } from '../ui/SafeText'

export function Glyph({ tone }: { tone: Tone }) {
  return <span className={`cj-glyph is-${tone}`} aria-hidden="true" />
}

export function Badge({ children, filled }: { children: ReactNode; filled?: boolean }) {
  return <span className={`cj-badge${filled ? ' is-filled' : ''}`}>{children}</span>
}

export function Head({
  badge,
  title,
  meta,
  mono,
  tags,
}: {
  badge?: ReactNode
  title: ReactNode
  meta?: ReactNode
  mono?: boolean
  tags?: CanvasObject['tags']
}) {
  return (
    <div className="cj-head">
      {badge}
      <span className={`cj-title${mono ? ' is-mono' : ''}`}>{title}</span>
      {!!tags?.length && (
        // One group that wraps under the title when both don't fit: the
        // name is never squeezed to "c…" by its tags.
        <span className="cj-tags">
          {tags.slice(0, 3).map((t) => (
            <span key={`${t.widget}-${t.record}`} className="cj-tag">
              ◎ <SafeText text={t.tag} />
            </span>
          ))}
          {tags.length > 3 && <span className="cj-tag is-more">+{tags.length - 3}</span>}
        </span>
      )}
      {meta !== undefined && meta !== '' && <span className="cj-meta">{meta}</span>}
    </div>
  )
}

const SIGNAL_WORD: Record<Tone, string> = {
  fail: 'failing',
  watch: 'watch',
  needs: 'needs you',
  changed: 'changed',
}

export function SignalLine({ signal }: { signal: ObjSignal | null }) {
  if (!signal) return null
  return (
    <div className={`cj-signal is-${signal.tone}`}>
      <Glyph tone={signal.tone} />
      <span className="sr-only">{SIGNAL_WORD[signal.tone]}: </span>
      <SafeText text={signal.label} />
    </div>
  )
}

export function Body({ children, clamp = 4 }: { children: ReactNode; clamp?: number }) {
  return (
    <p className="cj-body" style={{ WebkitLineClamp: clamp }}>
      {children}
    </p>
  )
}

export function Footer({ children }: { children: ReactNode }) {
  if (children === null || children === undefined || children === '') return null
  return <div className="cj-footer">{children}</div>
}
