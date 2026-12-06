/** Small pieces from the kit: signal glyphs, chips, avatars, marks. */
import type { ReactNode } from 'react'
import type { Mark, Rollup, Severity } from '../api/types'
import { SEVERITY_WORD, actorKind, markText } from '../lib/format'

/** The shape carries the meaning: circle (act now), ring (needs you), square (watch), gray ring (changed). */
export function Glyph({ severity, size = 8 }: { severity: Severity | 'quiet'; size?: number }) {
  return (
    <span
      className={`glyph glyph-${severity}`}
      style={{ width: size, height: size }}
      role="img"
      aria-label={severity === 'quiet' ? 'quiet' : SEVERITY_WORD[severity]}
    />
  )
}

export function RollupChips({ rollup, children }: { rollup: Rollup; children?: ReactNode }) {
  const order: Severity[] = ['act_now', 'needs_you', 'watch', 'changed']
  return (
    <div className="rollup" role="status">
      {order
        .filter((s) => rollup[s] > 0)
        .map((s) => (
          <span key={s} className="chip">
            <Glyph severity={s} size={7} />
            {rollup[s]} {SEVERITY_WORD[s]}
          </span>
        ))}
      {children}
    </div>
  )
}

export function Avatar({ actor }: { actor: string }) {
  const kind = actorKind(actor)
  return (
    <span className={`avatar avatar-${kind}`} aria-hidden="true">
      {{ agent: 'CC', user: 'You', engine: 'Cj' }[kind]}
    </span>
  )
}

export function MarkTag({ mark }: { mark: Mark | string | null | undefined }) {
  const text = markText(mark)
  return text ? <span className="mark">{text}</span> : null
}

export function KindTag({ children }: { children: ReactNode }) {
  return <span className="kind-tag">{children}</span>
}

export function ChatIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
    </svg>
  )
}

export function CloseIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

export function LockIcon() {
  return (
    <svg width="12" height="14" viewBox="0 0 12 14" fill="none" aria-hidden="true">
      <rect x="1.5" y="6" width="9" height="7" rx="1.5" stroke="currentColor" strokeWidth="1.4" />
      <path d="M3.5 6V4.5a2.5 2.5 0 015 0V6" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  )
}

export function Check() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <path d="M2 6.5l2.5 2.5L10 3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
