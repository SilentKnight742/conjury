/**
 * The frame's chrome (rules.md section 1): the header (breadcrumb, ↰, a
 * one-line summary, the agent's status pill), the left rail (HERE: this
 * layer's tools), the right rail (ASKED: widgets you asked for) and the
 * chat dock. Flyouts, threads and the live line come at checkpoint 2.
 */
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { Rails } from '../api/types'
import { SafeText } from '../ui/SafeText'
import { Icon } from './icons'

export type AgentState = 'idle' | 'working' | 'needs' | 'lost' | 'none'

const AGENT_TEXT: Record<AgentState, string> = {
  idle: 'Claude Code · idle',
  working: 'Claude Code · working',
  needs: 'Claude Code · needs you',
  lost: 'Claude Code · disconnected',
  none: 'No agent connected',
}

export function Header({
  trail,
  summary,
  agent,
  onTrail,
  onUp,
}: {
  trail: { id: number; title: string }[]
  summary: string
  agent: AgentState
  onTrail: (id: number) => void
  onUp: () => void
}) {
  return (
    <header className="cj-header">
      <Link to="/" className="cj-brand" aria-label="All spaces" />
      <nav className="cj-crumbs" aria-label="Breadcrumb">
        {trail.map((t, i) => (
          <span key={t.id}>
            {i > 0 && <span className="cj-crumb-sep">›</span>}
            {i === trail.length - 1 ? (
              <strong aria-current="page"><SafeText text={t.title} /></strong>
            ) : (
              <button type="button" onClick={() => onTrail(t.id)}>
                <SafeText text={t.title} />
              </button>
            )}
          </span>
        ))}
      </nav>
      <button type="button" className="cj-up" onClick={onUp} disabled={trail.length < 2} aria-label="Up one layer (Backspace)" title="Up one layer · Backspace">
        ↰
      </button>
      <span className="cj-header-sep" aria-hidden="true" />
      <p className="cj-summary"><SafeText text={summary} /></p>
      <span className={`cj-status is-${agent}`} role="status">
        <span className="cj-status-dot" aria-hidden="true" />
        {AGENT_TEXT[agent]}
      </span>
    </header>
  )
}

const HERE_TOOLS = [
  { icon: 'overview', title: 'Overview' },
  { icon: 'search', title: 'Search' },
  { icon: 'file', title: 'Files' },
  { icon: 'history', title: 'History' },
]

export function LeftRail() {
  return (
    <nav className="cj-rail is-left" aria-label="Here">
      <div className="cj-rail-label">HERE</div>
      {HERE_TOOLS.map((t) => (
        <button key={t.icon} type="button" className="cj-railbtn" aria-label={t.title} title={t.title}>
          <Icon name={t.icon} />
        </button>
      ))}
    </nav>
  )
}

export function RightRail({ rails }: { rails: Rails | undefined }) {
  return (
    <nav className="cj-rail is-right" aria-label="Asked">
      <div className="cj-rail-label">ASKED</div>
      {(rails?.right ?? []).map((w) => (
        <button key={w.id} type="button" className="cj-railbtn" aria-label={w.title} title={w.title}>
          <Icon name={w.icon} />
          {w.badge?.type === 'count' && w.badge.n > 0 && <span className="cj-railcount">{w.badge.n}</span>}
        </button>
      ))}
      <button type="button" className="cj-railbtn" aria-label="Ask for a widget in the chat" title="Ask for a widget in the chat">
        <Icon name="add" />
      </button>
    </nav>
  )
}

export function Dock({
  layer,
  connected,
  onSend,
}: {
  layer: string
  connected: boolean
  onSend: (text: string) => Promise<unknown>
}) {
  const [text, setText] = useState('')
  const box = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (e.key === '/' && !['INPUT', 'TEXTAREA'].includes(t.tagName) && !t.isContentEditable) {
        e.preventDefault()
        box.current?.focus()
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])
  const send = () => {
    const t = text.trim()
    if (!t || !connected) return
    void onSend(t).then(() => setText(''))
  }
  return (
    <form
      className="cj-dock"
      onSubmit={(e) => {
        e.preventDefault()
        send()
      }}
    >
      <button type="button" className="cj-threadchip" aria-label="Thread: General">
        <Icon name="chat" />
        <span>General</span>
        <span aria-hidden="true">⌄</span>
      </button>
      <input
        ref={box}
        className="cj-dock-input"
        value={text}
        disabled={!connected}
        onChange={(e) => setText(e.target.value)}
        placeholder={connected ? `Ask about ${layer}…` : 'Connect Claude Code to ask'}
        aria-label="Message"
        maxLength={2000}
      />
      <span className="cj-scopechip" title="Asked about this layer">
        <span className="cj-node-icon" aria-hidden="true" />
        <SafeText text={layer} />
      </span>
      <kbd className="cj-slash">/</kbd>
      <button type="submit" className="cj-send" aria-label="Send" disabled={!connected || !text.trim()}>
        ↑
      </button>
    </form>
  )
}
