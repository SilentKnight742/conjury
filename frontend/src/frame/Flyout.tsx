/**
 * A widget's flyout (376 wide, beside the right rail): header (name, where
 * it was asked, ⋯ for "Change it in the chat" and "Remove widget", ×),
 * "Made from tested blocks" for widgets built in the chat, filter chips,
 * the list, the overlay switch, and the footer: "Place on canvas", or once
 * placed "On canvas · … →", which moves the camera to it. Every value from
 * GitHub or the agent goes through SafeText.
 */
import { useState } from 'react'
import type { RailWidget } from '../api/types'
import { cell, chipsOf, filtered, first } from './widgetList'
import { SafeText } from '../ui/SafeText'
import { Icon } from './icons'

export function Flyout({
  widget,
  filter,
  overlays,
  onFilter,
  onOverlays,
  onClose,
  onPlace,
  onJump,
  onRemove,
  onChange,
  onAsk,
}: {
  widget: RailWidget
  filter: string | null
  overlays: boolean
  onFilter: (v: string | null) => void
  onOverlays: (on: boolean) => void
  onClose: () => void
  onPlace: (value: string | null) => void
  onJump: () => void
  onRemove: () => void
  onChange: () => void
  onAsk: (text: string) => void
}) {
  const [menu, setMenu] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [open, setOpen] = useState<number | null>(null)
  const rows = filtered(widget, filter)
  const chips = chipsOf(widget)
  const c = widget.config
  const madeFrom = c.made_from ?? []
  const chosen = chips.find((x) => x.value === filter) ?? chips[0]
  return (
    <aside className="cj-flyout" aria-label={`${widget.title} widget`}>
      <header className="cj-flyout-head">
        <span className="cj-flyout-icon"><Icon name={widget.icon} /></span>
        <div className="cj-flyout-title">
          <strong><SafeText text={widget.title} /></strong>
          <span className="cj-meta-left">asked at <SafeText text={widget.asked_at ?? 'this space'} /></span>
        </div>
        <button type="button" className="cj-iconbtn" aria-label="More" aria-expanded={menu} onClick={() => setMenu((m) => !m)}>
          ⋯
        </button>
        <button type="button" className="cj-iconbtn" aria-label="Close" onClick={onClose}>
          ×
        </button>
        {menu && (
          <div className="cj-menu" role="menu">
            <button type="button" role="menuitem" onClick={() => (setMenu(false), onChange())}>
              Change it in the chat
            </button>
            <button type="button" role="menuitem" onClick={() => (setMenu(false), setConfirm(true))}>
              Remove widget
            </button>
          </div>
        )}
      </header>
      {confirm && (
        <div className="cj-confirm" role="alertdialog" aria-label="Remove this widget?">
          <strong>Remove <SafeText text={widget.title} />?</strong>
          <ul>
            {widget.placed && <li>its board on the canvas</li>}
            {widget.overlay && <li>its tags on files and counts on the map</li>}
            <li>its icon on the rail</li>
          </ul>
          <p className="cj-meta-left">Threads and notes that mention it stay.</p>
          <div className="cj-confirm-actions">
            <button type="button" className="cj-btn" onClick={() => setConfirm(false)}>
              Keep it
            </button>
            <button type="button" className="cj-btn is-ink" onClick={onRemove}>
              Remove
            </button>
          </div>
        </div>
      )}
      {madeFrom.length > 0 && (
        <div className="cj-madefrom">
          <span className="cj-caps">Made from tested blocks</span>
          <span><SafeText text={madeFrom.join(' · ')} /></span>
        </div>
      )}
      <div className="cj-chips" role="group" aria-label="Filter">
        {chips.map((x) => (
          <button key={x.label} type="button" className={`cj-chip${x.value === filter ? ' is-current' : ''}`} aria-pressed={x.value === filter} onClick={() => onFilter(x.value)}>
            <SafeText text={`${x.label} · ${x.n}`} />
          </button>
        ))}
      </div>
      <div className="cj-caps cj-flyout-label">
        {rows.length} {rows.length === 1 ? 'item' : 'items'}
        {chosen.value ? <> · <SafeText text={chosen.label} /></> : null}
      </div>
      <ul className="cj-flyout-list">
        {rows.map((r) => {
          const meta = cell(r, c.meta)
          const main = first(r, c.main, 'title', 'question', 'name')
          const sub = first(r, c.sub, 'summary', 'answer', 'relation')
          const isOpen = open === r.id
          return (
            <li key={r.id} className={isOpen ? 'is-open' : undefined}>
              <button type="button" className="cj-flyout-row" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : r.id)}>
                {meta && <span className="cj-badge is-ring">{c.meta === 'number' ? '#' : ''}<SafeText text={meta} /></span>}
                <span className="cj-flyout-text">
                  <span className="cj-flyout-main"><SafeText text={main} /></span>
                  {sub && <span className="cj-flyout-sub"><SafeText text={sub} /></span>}
                </span>
              </button>
              {isOpen && (
                <div className="cj-flyout-actions">
                  <button type="button" className="cj-btn is-small" onClick={() => onAsk(`About ${meta ? `#${meta} ` : ''}${main}: `)}>
                    Ask about it
                  </button>
                </div>
              )}
            </li>
          )
        })}
      </ul>
      {widget.overlay && (
        <label className="cj-switch cj-flyout-switch">
          <span className="cj-flyout-switchtext">
            Tags on files, counts on the map{chosen.value ? <>: <SafeText text={chosen.label} /> only</> : null}
          </span>
          <input type="checkbox" role="switch" checked={overlays} onChange={(e) => onOverlays(e.target.checked)} />
          <span className="cj-switch-track" aria-hidden="true" />
        </label>
      )}
      <footer className="cj-flyout-foot">
        {widget.placed ? (
          <button type="button" className="cj-btn" onClick={onJump}>
            On canvas · {widget.title} →
          </button>
        ) : (
          <>
            <button type="button" className="cj-btn is-ink" onClick={() => onPlace(filter)} disabled={!rows.length}>
              <Icon name="add" /> Place on canvas
            </button>
            <span className="cj-meta-left">as a board of these {rows.length}</span>
          </>
        )}
      </footer>
    </aside>
  )
}
