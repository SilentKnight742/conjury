/**
 * The frame's chrome (rules.md section 1): the header (breadcrumb, ↰, a
 * one-line summary, the agent's status pill), the left rail (HERE: this
 * layer's tools), the right rail (ASKED: widgets you asked for) and the
 * chat dock. Flyouts, threads and the live line come at checkpoint 2.
 */
import { useEffect, useRef, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { Rails } from '../api/types'
import { SafeText } from '../ui/SafeText'
import { Icon } from './icons'

export type AgentState = 'idle' | 'working' | 'needs' | 'lost' | 'paused' | 'none'

const AGENT_TEXT: Record<AgentState, string> = {
  idle: 'Claude Code · idle',
  working: 'Claude Code · working',
  needs: 'Claude Code · needs you',
  lost: 'Claude Code · disconnected',
  paused: 'Claude Code · paused',
  none: 'No agent connected',
}

export function Header({
  trail,
  summary,
  agent,
  onTrail,
  onUp,
  connectTo,
}: {
  trail: { id: number; title: string }[]
  summary: string
  agent: AgentState
  onTrail: (id: number) => void
  onUp: () => void
  /** Where to (re)connect Claude Code; the pill links there while no session is live. */
  connectTo?: string
}) {
  const offline = agent === 'none' || agent === 'paused' || agent === 'lost'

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
      {offline && connectTo ? (
        <Link to={connectTo} className={`cj-status is-${agent} is-link`} role="status" title="Connect Claude Code">
          <span className="cj-status-dot" aria-hidden="true" />
          {AGENT_TEXT[agent]} · Connect
        </Link>
      ) : (
        <span className={`cj-status is-${agent}`} role="status">
          <span className="cj-status-dot" aria-hidden="true" />
          {AGENT_TEXT[agent]}
        </span>
      )}
    </header>
  )
}

const HERE_TOOLS = [
  { icon: 'overview', title: 'Overview' },
  { icon: 'search', title: 'Search' },
  { icon: 'file', title: 'Files' },
  { icon: 'history', title: 'History' },
]

export function LeftRail({ open, onOpen }: { open: string | null; onOpen: (tool: string) => void }) {
  return (
    <nav className="cj-rail is-left" aria-label="Here">
      <div className="cj-rail-label">HERE</div>
      {HERE_TOOLS.map((t) => (
        <button
          key={t.icon}
          type="button"
          className={`cj-railbtn${open === t.icon ? ' is-open' : ''}`}
          aria-label={t.title}
          aria-pressed={open === t.icon}
          title={t.title}
          onClick={() => onOpen(t.icon)}
        >
          <Icon name={t.icon} />
        </button>
      ))}
    </nav>
  )
}

export function RightRail({
  rails,
  open,
  fresh,
  onOpen,
  onAsk,
}: {
  rails: Rails | undefined
  open: number | null
  /** A widget just built in the chat: it pops in with a bubble. */
  fresh: number | null
  onOpen: (id: number) => void
  onAsk: () => void
}) {
  return (
    <nav className="cj-rail is-right" aria-label="Asked">
      <div className="cj-rail-label">ASKED</div>
      {(rails?.right ?? []).map((w) => (
        <button
          key={w.id}
          type="button"
          className={`cj-railbtn${open === w.id ? ' is-open' : ''}${fresh === w.id ? ' is-new' : ''}`}
          aria-label={w.title}
          aria-pressed={open === w.id}
          title={w.title}
          onClick={() => onOpen(w.id)}
        >
          <Icon name={w.icon} />
          {w.signal === 'fail' ? (
            <span className="cj-railcount is-fail">1</span>
          ) : (
            w.badge?.type === 'count' && w.badge.n > 0 && <span className="cj-railcount">{w.badge.n}</span>
          )}
          {w.placed && <span className="cj-railplaced" aria-label="placed on the canvas" />}
          {fresh === w.id && <span className="cj-bubble">New widget</span>}
        </button>
      ))}
      <button type="button" className="cj-railbtn" aria-label="Ask for a widget in the chat" title="Ask for a widget in the chat" onClick={onAsk}>
        <Icon name="add" />
      </button>
    </nav>
  )
}

export interface Attachable {
  id: number
  name: string
}

export function Dock({
  layer,
  connected,
  offline,
  docked,
  needsRing,
  attached,
  candidates,
  threadOpen,
  switcher,
  draft,
  onDraft,
  onSend,
  onThread,
  onSwitcher,
  onFocus,
  onAttach,
  onDetach,
}: {
  layer: string
  connected: boolean
  /** The placeholder while no agent listens (paused: how to resume). */
  offline?: string
  /** Beside a peeked card: 460 wide, on this side. */
  docked: 'left' | 'right' | null
  needsRing?: boolean
  attached: Attachable[]
  candidates: Attachable[]
  threadOpen: boolean
  switcher: ReactNode
  draft: string
  onDraft: (t: string) => void
  onSend: (text: string, refs: number[]) => Promise<unknown>
  onThread: () => void
  onSwitcher: () => void
  onFocus: (focused: boolean) => void
  onAttach: (id: number) => void
  onDetach: (id: number) => void
}) {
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
  const at = draft.match(/@([\w.-]{0,40})$/)
  const matches = at ? candidates.filter((c) => c.name.toLowerCase().includes(at[1].toLowerCase())).slice(0, 6) : []
  const send = () => {
    const t = draft.trim()
    if (!t || !connected) return
    void onSend(t, attached.map((a) => a.id)).then(() => onDraft(''))
  }
  return (
    <div className={`cj-dockunit${docked ? ` is-docked is-${docked}` : ''}${threadOpen ? ' has-thread' : ''}`}>
      {switcher}
      {matches.length > 0 && (
        <ul className="cj-atlist" role="listbox" aria-label="Objects on this canvas">
          {matches.map((m) => (
            <li key={m.id}>
              <button
                type="button"
                role="option"
                aria-selected={false}
                onPointerDown={(e) => e.preventDefault()}
                onClick={() => {
                  onAttach(m.id)
                  onDraft(draft.replace(/@[\w.-]{0,40}$/, ''))
                  box.current?.focus()
                }}
              >
                <SafeText text={m.name} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {attached.length > 0 && (
        <div className="cj-attached" aria-label="Attached">
          {attached.map((a) => (
            <span key={a.id} className="cj-attachchip">
              <SafeText text={a.name} />
              <button type="button" aria-label={`Remove ${a.name}`} onPointerDown={(e) => e.preventDefault()} onClick={() => onDetach(a.id)}>
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      <form
        className={`cj-dock${needsRing ? ' is-needs' : ''}`}
        onSubmit={(e) => {
          e.preventDefault()
          send()
        }}
      >
        <button type="button" className={`cj-threadchip${threadOpen ? ' is-open' : ''}`} aria-label="Thread: General" aria-expanded={threadOpen} onClick={onThread}>
          <Icon name="chat" />
          <span>General</span>
          <span
            role="button"
            tabIndex={0}
            aria-label="Threads"
            className="cj-threadchev"
            onClick={(e) => {
              e.stopPropagation()
              onSwitcher()
            }}
            onKeyDown={(e) => e.key === 'Enter' && (e.stopPropagation(), onSwitcher())}
          >
            ⌄
          </span>
        </button>
        <input
          ref={box}
          className="cj-dock-input"
          value={draft}
          disabled={!connected}
          onFocus={() => onFocus(true)}
          onBlur={() => onFocus(false)}
          onChange={(e) => onDraft(e.target.value)}
          placeholder={connected ? `Ask about ${layer}…` : offline ?? 'Connect Claude Code to ask'}
          aria-label="Message"
          maxLength={2000}
        />
        <span className="cj-scopechip" title="Asked about this layer">
          <span className="cj-node-icon" aria-hidden="true" />
          <SafeText text={layer} />
        </span>
        <kbd className="cj-slash">/</kbd>
        <button type="submit" className="cj-send" aria-label="Send" disabled={!connected || !draft.trim()}>
          ↑
        </button>
      </form>
    </div>
  )
}
