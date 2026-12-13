/** The top bar: brand, breadcrumb, the repo, the steps (setup), the agent pill and the date. */
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { Pill } from '../live/pill'
import { fromLine, markText, today } from '../lib/format'
import type { SpaceStatus } from '../api/types'

export function Header({
  crumbs,
  repo,
  center,
  pill,
  summary,
}: {
  crumbs: { label: string; to?: string }[]
  repo?: string | null
  center?: ReactNode
  pill?: Pill | null
  /** The space's summary lines, shown under the breadcrumb as one line. */
  summary?: SpaceStatus['summary']
}) {
  const repoName = repo?.replace(/^https?:\/\/github\.com\//, '').replace(/\/$/, '')
  return (
    <header className="topbar">
      <div className="topbar-title">
      <nav aria-label="Breadcrumb" className="crumbs">
        <Link to="/" className="brand" aria-label="All spaces" />
        {crumbs.map((c, i) => (
          <span key={i} className="crumb">
            {i > 0 && <span className="crumb-sep">/</span>}
            {c.to ? <Link to={c.to}>{c.label}</Link> : <span aria-current="page">{c.label}</span>}
          </span>
        ))}
        {repoName && (
          <span className="repo-pill mono">
            {repoName}
            <span className="faint"> · read-only</span>
          </span>
        )}
      </nav>
      {summary && <Subtitle summary={summary} />}
      </div>
      {center && <div className="topbar-center">{center}</div>}
      <div className="topbar-right">
        {pill && (
          <span className={`agent-pill tone-${pill.tone}`} role="status">
            <span className="pill-glyph" aria-hidden="true" />
            {pill.text}
          </span>
        )}
        <span className="date">{today()}</span>
      </div>
    </header>
  )
}

function Subtitle({ summary }: { summary: NonNullable<SpaceStatus['summary']> }) {
  const lines = summary.text.split('\n').map((l) => l.trim()).filter(Boolean)
  const from = [fromLine([summary.source]), markText(summary.tainted ? 'outside' : summary.mark)].filter(Boolean).join(' · ')
  return (
    <p className="topbar-sub" title={lines.join('\n') + (from ? `\n${from}` : '')}>
      {lines.join(' · ')}
      {from && <span className="faint"> · {from}</span>}
    </p>
  )
}

export function Steps({ at }: { at: 0 | 1 | 2 | 3 }) {
  const steps = ['Brief', 'Questions', 'Outline', 'Build']
  return (
    <ol className="steps" aria-label="Steps">
      {steps.map((s, i) => (
        <li key={s} className={i < at ? 'is-done' : i === at ? 'is-current' : 'is-next'} aria-current={i === at ? 'step' : undefined}>
          {i < at && '✓ '}
          {s}
          {i === at && <span className="steps-of">{' · '}{i + 1} of {steps.length}</span>}
        </li>
      ))}
    </ol>
  )
}
