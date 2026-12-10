/**
 * The left rail's tools for this layer (HERE): Overview (the landing card's
 * index), Search (the whole space), Files (the files on this canvas) and
 * History (what changed here). Each opens as a flyout beside the left rail.
 */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client'
import type { LayerCanvas } from '../api/types'
import { actorName, clock } from '../lib/format'
import { SafeText } from '../ui/SafeText'

export type HereTool = 'overview' | 'search' | 'file' | 'history'

export function HereFlyout({
  tool,
  space,
  canvas,
  onClose,
  onSection,
  onObject,
  onNode,
}: {
  tool: HereTool
  space: number
  canvas: LayerCanvas
  onClose: () => void
  onSection: (id: number) => void
  onObject: (id: number) => void
  onNode: (id: number) => void
}) {
  const [q, setQ] = useState('')
  const search = useQuery({
    queryKey: ['search', space, q],
    queryFn: () => api.search(space, q),
    enabled: tool === 'search' && q.trim().length > 1,
  })
  const history = useQuery({
    queryKey: ['node-events', canvas.node.id],
    queryFn: () => api.nodeEvents(canvas.node.id),
    enabled: tool === 'history',
  })
  const title = { overview: 'Overview', search: 'Search', file: 'Files', history: 'History' }[tool]
  const files = canvas.sections.flatMap((s) => s.objects.filter((o) => o.block === 'file').map((o) => ({ o, s })))
  return (
    <aside className="cj-flyout is-left" aria-label={title}>
      <header className="cj-flyout-head">
        <div className="cj-flyout-title">
          <strong>{title}</strong>
          <span className="cj-meta-left">here · <SafeText text={canvas.node.title} /></span>
        </div>
        <button type="button" className="cj-iconbtn" aria-label="Close" onClick={onClose}>
          ×
        </button>
      </header>
      {tool === 'overview' && (
        <ul className="cj-flyout-list">
          {canvas.landing.index.map((row) => (
            <li key={row.section}>
              <button type="button" className="cj-flyout-row" onClick={() => onSection(row.section)}>
                <span className="cj-flyout-main"><SafeText text={row.title} /></span>
                <span className="cj-meta">{row.count}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {tool === 'search' && (
        <>
          <input className="cj-flyout-input" autoFocus placeholder="Find a file, an area, an issue…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" maxLength={100} />
          <ul className="cj-flyout-list">
            {(search.data?.hits ?? []).map((h) => (
              <li key={`${h.type}-${h.id}`}>
                <button type="button" className="cj-flyout-row" onClick={() => (h.type === 'node' ? onNode(h.id) : h.node !== undefined && onNode(h.node))}>
                  <span className="cj-flyout-text">
                    <span className="cj-flyout-main"><SafeText text={h.title ?? ''} /></span>
                    <span className="cj-flyout-sub"><SafeText text={h.trail.map((t) => t.title).join(' › ')} /></span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {tool === 'file' && (
        <ul className="cj-flyout-list">
          {files.map(({ o, s }) => (
            <li key={o.id}>
              <button type="button" className="cj-flyout-row" onClick={() => onObject(o.id)}>
                <span className="cj-flyout-text">
                  <span className="cj-flyout-main mono"><SafeText text={String(o.fields.name?.value ?? o.fields.title?.value ?? '')} /></span>
                  <span className="cj-flyout-sub"><SafeText text={s.title} /></span>
                </span>
              </button>
            </li>
          ))}
          {!files.length && <li className="cj-meta-left cj-flyout-empty">No files on this canvas.</li>}
        </ul>
      )}
      {tool === 'history' && (
        <ul className="cj-flyout-list">
          {(history.data?.events ?? []).slice(0, 30).map((e) => (
            <li key={e.id} className="cj-flyout-row is-static">
              <span className="cj-flyout-text">
                <span className="cj-flyout-main">
                  {actorName(e.actor)} · {e.operations.length} {e.operations.length === 1 ? 'change' : 'changes'}
                </span>
                <span className="cj-flyout-sub">{clock(e.time)} · {e.operations.map((o) => o.op.replace(/_/g, ' ')).slice(0, 3).join(', ')}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
