/**
 * A canvas: the dot field, node cards, dashed cards for approved or proposed
 * nodes not built yet, and widgets, all on a 20 px grid. Cards drag freely
 * and snap to the nearest free spot; the new position is saved (an event
 * by you).
 *
 * Clicking a card turns that same card into its preview, in place: it grows
 * to 600 x 700 (clamped inside the visible canvas) while the rest of the
 * space fades to 22% and the dots to 35%. A transparent layer under it
 * catches outside clicks; Escape and x close it too.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { Canvas, ChildCard, Count, Ghost, Widget } from '../api/types'
import { Chat } from '../chat/Chat'
import { countLabel, fromLine, mergeCounts, sortSignals } from '../lib/format'
import { CloseIcon, Glyph } from '../ui/bits'
import { SafeText } from '../ui/SafeText'
import { WidgetView } from '../widgets/WidgetView'
import { DotCanvas, type Ripple } from './DotCanvas'
import { GRID, NODE_W, cardHeight, freeSpot, previewRect, snap, type Rect } from './geometry'

type Item =
  | { kind: 'node'; key: string; rect: Rect; node: ChildCard }
  | { kind: 'ghost'; key: string; rect: Rect; ghost: Ghost }
  | { kind: 'widget'; key: string; rect: Rect; widget: Widget }

function layout(
  canvas: Canvas,
  moved: Map<string, { x: number; y: number }>,
  building: boolean,
  width: number,
): Item[] {
  const items: Item[] = []
  const rects: Rect[] = []
  const place = (key: string, want: Rect, fixed: boolean) => {
    const m = moved.get(key)
    const rect = m ? { ...want, ...m } : fixed ? want : freeSpot(want, rects)
    rects.push(rect)
    return rect
  }
  for (const w of canvas.widgets) {
    const p = w.placement
    items.push({
      kind: 'widget',
      key: `widget:${w.id}`,
      widget: w,
      rect: place(`widget:${w.id}`, { x: p?.x ?? 20, y: p?.y ?? 60, w: p?.w ?? 380, h: p?.h ?? 300 }, !!p),
    })
  }
  for (const n of canvas.children) {
    const signals = Math.min(2, n.signals.length)
    const h = cardHeight(signals, building && n.counts.length > 0)
    const p = n.placement
    items.push({
      kind: 'node',
      key: `node:${n.id}`,
      node: n,
      rect: place(`node:${n.id}`, { x: p?.x ?? 20, y: p?.y ?? 420, w: NODE_W, h }, !!p),
    })
  }
  // Dashed cards go to the right of the node cards, in their row.
  const cards = items.filter((i) => i.kind === 'node').map((i) => i.rect)
  let right = cards.length ? Math.max(...cards.map((r) => r.x + r.w)) + 40 : 20
  let rowY = cards.length ? Math.min(...cards.map((r) => r.y)) : 300
  if (right + NODE_W > width - 20) {
    // No room in the row: start a new one under everything.
    right = 20
    rowY = Math.max(300, ...rects.map((r) => r.y + r.h)) + 40
  }
  for (const g of canvas.ghosts) {
    items.push({
      kind: 'ghost',
      key: `ghost:${g.item}`,
      ghost: g,
      rect: place(`ghost:${g.item}`, { x: right, y: rowY, w: NODE_W, h: 84 }, false),
    })
  }
  return items
}

function Facts({ counts }: { counts: Count[] }) {
  return (
    <span className="facts">
      {mergeCounts(counts).map((c) => {
        const [v, l] = countLabel(c)
        return (
          <span key={c.many} className="fact">
            <b>{v}</b> {l}
          </span>
        )
      })}
    </span>
  )
}

function NodeCard({
  item,
  open,
  dim,
  rect,
  fresh,
  writing,
  building,
  space,
  connected,
  onOpen,
  onEnter,
  onClose,
  dragHandlers,
  onKey,
}: {
  item: Extract<Item, { kind: 'node' }>
  open: boolean
  dim: boolean
  rect: Rect
  fresh: boolean
  writing: boolean
  building: boolean
  space: number
  connected: boolean
  onOpen: () => void
  onEnter: () => void
  onClose: () => void
  dragHandlers: { onPointerDown: (e: React.PointerEvent) => void }
  onKey: (e: React.KeyboardEvent) => void
}) {
  const n = item.node
  const signals = sortSignals(n.signals).slice(0, 2)
  const top = signals[0]
  const attention = signals.length > 0
  return (
    <section
      className={`node-card${attention ? ' has-signal' : ''}${open ? ' is-open' : ''}${dim ? ' is-dim' : ''}${fresh ? ' is-new' : ''}`}
      style={{ left: rect.x, top: rect.y, width: rect.w, height: rect.h }}
      aria-label={n.title}
    >
      <button
        type="button"
        className="compact"
        tabIndex={open ? -1 : 0}
        aria-label={`${n.title}${top ? `: ${top.label}` : ''}. Click to preview here.`}
        onClick={onOpen}
        onKeyDown={onKey}
        {...dragHandlers}
      >
        <span className="card-head">
          {top && <Glyph severity={top.severity} size={9} />}
          <span className="node-title">{n.title}</span>
          {fresh && <span className="new-tag">NEW</span>}
          {writing && (
            <span className="writing">
              <span className="pulse" aria-hidden="true" />
              writing
            </span>
          )}
        </span>
        {signals.map((s) => (
          <span key={s.rule + s.record} className="card-signal">
            <Glyph severity={s.severity} />
            <span className="signal-text">
              <span className="signal-label">
                <SafeText text={s.label} />
              </span>
              {s.detail && (
                <span className="signal-sub">
                  <SafeText text={s.detail} />
                </span>
              )}
            </span>
          </span>
        ))}
        {!attention && building && n.counts.length > 0 && <Facts counts={n.counts} />}
      </button>
      {open && (
        <div className="preview">
          <div className="preview-head">
            {top && <Glyph severity={top.severity} size={9} />}
            <span className="preview-title">
              <h2>{n.title}</h2>
              {n.lead && (
                <span className="lead">
                  <SafeText text={n.lead} />
                </span>
              )}
            </span>
            <button type="button" className="btn btn-primary" onClick={onEnter}>
              Open
            </button>
            <button type="button" className="icon-btn" aria-label="Close preview" onClick={onClose}>
              <CloseIcon />
            </button>
          </div>
          <div className="preview-attention">
            {signals.map((s) => (
              <div key={s.rule + s.record} className={`strip strip-${s.severity}`}>
                <Glyph severity={s.severity} />
                <div className="strip-text">
                  <span className="strip-label">
                    <SafeText text={s.label} />
                  </span>
                  {s.quote && (
                    <span className="strip-quote">
                      “<SafeText text={s.quote} />”
                    </span>
                  )}
                  <span className="strip-src">
                    {[s.detail, fromLine(s.sources)].filter(Boolean).join(' · ')}
                    {s.tainted && ' · ↗ outside data'}
                  </span>
                </div>
              </div>
            ))}
            {!attention && <span className="quiet-line">Nothing needs you here.</span>}
            <span className="fact-chips">
              {mergeCounts(n.counts).map((c) => {
                const [v, l] = countLabel(c)
                return (
                  <span key={c.many} className="fact-chip">
                    <b>{v}</b> {l}
                  </span>
                )
              })}
            </span>
          </div>
          <Chat space={space} node={n.id} title={n.title} connected={connected} scope="the agent here sees this node only" />
        </div>
      )}
    </section>
  )
}

export function Board({
  space,
  canvas,
  connected,
  building,
  fresh,
  writing,
  ticked,
  onEnter,
  onOpenRecord,
  overlay,
  previewable = true,
}: {
  space: number
  canvas: Canvas
  connected: boolean
  building: boolean
  fresh: Set<number>
  writing: Set<number>
  ticked: Set<number>
  onEnter: (node: number) => void
  onOpenRecord: (record: number) => void
  overlay?: ReactNode
  previewable?: boolean
}) {
  const qc = useQueryClient()
  const box = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ w: 1440, h: 844 })
  const [view, setView] = useState({ x: 0, y: 0 })
  const [openId, setOpenId] = useState<number | null>(null)
  const [moved, setMoved] = useState(new Map<string, { x: number; y: number }>())
  const [drag, setDrag] = useState<{ key: string; rect: Rect; foot: Rect } | null>(null)
  const dragStart = useRef<{ key: string; x: number; y: number; rect: Rect; moved: boolean } | null>(null)
  const suppressClick = useRef(false)

  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const update = () => {
      setSize({ w: el.clientWidth, h: el.clientHeight })
      setView({ x: el.scrollLeft, y: el.scrollTop })
    }
    update()
    const ro = new ResizeObserver(update)
    ro.observe(el)
    el.addEventListener('scroll', update)
    return () => {
      ro.disconnect()
      el.removeEventListener('scroll', update)
    }
  }, [])

  useEffect(() => {
    if (openId === null) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpenId(null)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [openId])

  const items = useMemo(() => layout(canvas, moved, building, size.w), [canvas, moved, building, size.w])
  const save = useMutation({
    mutationFn: ({ target, x, y }: { target: { type: string; id: number }; x: number; y: number }) =>
      api.place(canvas.node.id, target, x, y),
    onSettled: () => qc.invalidateQueries({ queryKey: ['canvas', space, canvas.node.id] }),
  })

  const persist = (key: string, rect: Rect) => {
    setMoved((m) => new Map(m).set(key, { x: rect.x, y: rect.y }))
    const [type, id] = key.split(':')
    if (type === 'node' || type === 'widget') save.mutate({ target: { type, id: Number(id) }, x: rect.x, y: rect.y })
  }

  const others = (key: string) => items.filter((i) => i.key !== key).map((i) => i.rect)
  const contentW = Math.max(size.w, ...items.map((i) => i.rect.x + i.rect.w + 40))
  const contentH = Math.max(size.h, ...items.map((i) => i.rect.y + i.rect.h + 40))

  const dragHandlers = (item: Item) => ({
    onPointerDown: (e: React.PointerEvent) => {
      if (openId !== null || e.button !== 0) return
      dragStart.current = { key: item.key, x: e.clientX, y: e.clientY, rect: item.rect, moved: false }
      const onMove = (ev: PointerEvent) => {
        const d = dragStart.current
        if (!d) return
        const dx = ev.clientX - d.x
        const dy = ev.clientY - d.y
        if (!d.moved && Math.abs(dx) + Math.abs(dy) < 5) return
        d.moved = true
        const rect = { ...d.rect, x: Math.max(0, d.rect.x + dx), y: Math.max(0, d.rect.y + dy) }
        setDrag({ key: d.key, rect, foot: freeSpot({ ...rect, x: snap(rect.x), y: snap(rect.y) }, others(d.key)) })
      }
      const onUp = () => {
        window.removeEventListener('pointermove', onMove)
        window.removeEventListener('pointerup', onUp)
        const d = dragStart.current
        dragStart.current = null
        setDrag((current) => {
          if (d?.moved && current) {
            suppressClick.current = true
            persist(current.key, current.foot)
          }
          return null
        })
      }
      window.addEventListener('pointermove', onMove)
      window.addEventListener('pointerup', onUp)
    },
  })

  const onKey = (item: Item) => (e: React.KeyboardEvent) => {
    const step = { ArrowLeft: [-GRID, 0], ArrowRight: [GRID, 0], ArrowUp: [0, -GRID], ArrowDown: [0, GRID] }[e.key]
    if (!step) return
    e.preventDefault()
    persist(item.key, { ...item.rect, x: Math.max(0, item.rect.x + step[0]), y: Math.max(0, item.rect.y + step[1]) })
  }

  const ripples: Ripple[] = items
    .filter((i) => (i.kind === 'node' && fresh.has(i.node.id)) || (i.kind === 'widget' && fresh.has(i.widget.id)))
    .map((i) => ({ key: i.key, x: i.rect.x + i.rect.w / 2, y: i.rect.y + i.rect.h / 2 }))

  const visible = { w: size.w, h: size.h }
  return (
    <div className={`board${openId !== null ? ' has-preview' : ''}`} ref={box}>
      <div className="board-inner" style={{ width: contentW, height: contentH }}>
        <DotCanvas width={contentW} height={contentH} foot={drag?.foot ?? null} ripples={ripples} dim={openId !== null} />
        <div className={`board-overlay${openId !== null ? ' is-dim' : ''}`}>{overlay}</div>
        {openId !== null && (
          <button type="button" className="close-catcher" aria-label="Close preview" onClick={() => setOpenId(null)} />
        )}
        {drag && <div className="landing" style={{ left: drag.foot.x, top: drag.foot.y, width: drag.foot.w, height: drag.foot.h }} />}
        {items.map((item) => {
          const dragged = drag?.key === item.key
          const base = dragged ? drag.rect : item.rect
          if (item.kind === 'node') {
            const open = openId === item.node.id
            const pr = previewRect({ ...base, x: base.x - view.x, y: base.y - view.y }, visible)
            const rect = open ? { ...pr, x: pr.x + view.x, y: pr.y + view.y } : base
            return (
              <div key={item.key} className={dragged ? 'is-dragging' : undefined}>
                <NodeCard
                  item={item}
                  rect={rect}
                  open={open}
                  dim={openId !== null && !open}
                  fresh={fresh.has(item.node.id)}
                  writing={writing.has(item.node.id)}
                  building={building}
                  space={space}
                  connected={connected}
                  onOpen={() => {
                    if (suppressClick.current) {
                      suppressClick.current = false
                      return
                    }
                    if (previewable) setOpenId(item.node.id)
                    else onEnter(item.node.id)
                  }}
                  onEnter={() => onEnter(item.node.id)}
                  onClose={() => setOpenId(null)}
                  dragHandlers={dragHandlers(item)}
                  onKey={onKey(item)}
                />
              </div>
            )
          }
          if (item.kind === 'ghost') {
            const g = item.ghost
            return (
              <div
                key={item.key}
                className={`ghost-card${g.state === 'proposed' ? ' is-proposed' : ''}${openId !== null ? ' is-dim' : ''}`}
                style={{ left: base.x, top: base.y, width: base.w, minHeight: base.h }}
              >
                <span className="ghost-title">{g.title}</span>
                <span className="ghost-sub">
                  {g.state === 'proposed'
                    ? 'proposed · not built until you approve'
                    : g.deferred
                      ? `${g.contents ? '' : ''}Waits for your pick · not built yet`
                      : 'not built yet'}
                </span>
              </div>
            )
          }
          return (
            <div
              key={item.key}
              className={`widget-slot${dragged ? ' is-dragging' : ''}${openId !== null ? ' is-dim' : ''}${fresh.has(item.widget.id) ? ' is-new' : ''}`}
              style={{ left: base.x, top: base.y, width: base.w }}
            >
              <div className="widget-grip" aria-hidden="true" {...dragHandlers(item)} />
              <WidgetView widget={item.widget} space={space} fresh={fresh} ticked={ticked} onOpenRecord={onOpenRecord} />
            </div>
          )
        })}
      </div>
    </div>
  )
}
