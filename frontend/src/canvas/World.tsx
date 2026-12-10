/**
 * The canvas of one layer: one transformed element (translate + scale) over
 * the dot grid, drawn from the layout. Input (rules.md section 2):
 * - drag empty canvas, scroll: pan; Shift+scroll: sideways; Space- or
 *   middle-drag: pan over objects; Ctrl/Cmd+scroll or pinch: zoom around the
 *   pointer, bounded; "Scroll zooms" swaps scroll and Ctrl+scroll;
 * - Shift+drag: a selection box; objects inside get the ink ring;
 * - drag a section's title to move it, an edge or corner to size it (never
 *   smaller than its contents); both settle on the 10 px grid; dragging
 *   near the edge auto-pans, faster the deeper in;
 * - no text selection and no browser menu on the canvas.
 * The camera moves 1:1 with input (no easing); only asked-for jumps animate.
 */
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type PointerEvent as RPointerEvent } from 'react'
import type { CanvasNodeCard, CanvasObject, CanvasSection, LayerCanvas } from '../api/types'
import type { BlockContext } from '../blocks/blocks'
import { ringOf, timeAgo } from '../blocks/fields'
import { blockFor } from '../blocks/registry'
import { LandingCard } from '../blocks/Landing'
import { NodeCard } from '../blocks/NodeCard'
import { Glyph } from '../blocks/parts'
import { SafeText } from '../ui/SafeText'
import { clampPan, edgeSpeed, zoomAt, type Camera, type Viewport } from './camera'
import { snap, type Layout, type Rect, type SectionLayout } from './layout'

export interface WorldProps {
  canvas: LayerCanvas
  sections: CanvasSection[]
  nodes: CanvasNodeCard[]
  layout: Layout
  cam: Camera
  animate: boolean
  vp: Viewport
  zRange: [number, number]
  scrollZooms: boolean
  connected: boolean
  ringed: number | null
  selected: Set<number>
  /** Objects attached to the message you are writing (ink ring). */
  attached: Set<number>
  /** Objects arriving now, paced: they rise in. */
  arriving: Set<number>
  /** Temporary sections in focus, laid out where they opened. */
  temps: { section: CanvasSection; layout: SectionLayout; widget: string | null }[]
  /** The agent's object on this canvas while it works (the ink dot). */
  agentAt: number | null
  ctx: BlockContext
  /** A click on an object (attaches it while you write). */
  onObject: (id: number) => void
  onKeepTemp: (id: number) => void
  onCloseTemp: (id: number) => void
  /** The camera moved by input: no easing. */
  onCamera: (cam: Camera) => void
  onSelect: (ids: Set<number>) => void
  onHeights: (heights: Map<number, number>) => void
  onLanding: (size: { w: number; h: number }) => void
  onIndex: (section: number) => void
  onCta: (kind: 'read' | 'ask') => void
  onMoveSection: (id: number, x: number, y: number) => void
  onSizeSection: (id: number, w: number, h: number) => void
  onGrow: (id: number) => void
  /** Any input: pauses Follow (later), stops an animated move. */
  onInput: () => void
}

type Drag =
  | { kind: 'pan'; sx: number; sy: number; cam: Camera }
  | { kind: 'select'; sx: number; sy: number; x: number; y: number }
  | { kind: 'move'; id: number; px: number; py: number; x0: number; y0: number; x: number; y: number }
  | { kind: 'size'; id: number; edge: string; px: number; py: number; w0: number; h0: number; minW: number; minH: number; w: number; h: number }

const isTyping = (el: EventTarget | null) =>
  el instanceof HTMLElement && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))

export function World(p: WorldProps) {
  const host = useRef<HTMLDivElement>(null)
  const [drag, setDrag] = useState<Drag | null>(null)
  const dragRef = useRef<Drag | null>(null)
  const pointer = useRef({ x: 0, y: 0 })
  const space = useRef(false)
  const camRef = useRef(p.cam)
  camRef.current = p.cam
  const props = useRef(p)
  props.current = p

  // Space held: drag pans over objects.
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.code === 'Space' && !isTyping(e.target)) {
        space.current = true
        if (!e.repeat) e.preventDefault()
      }
    }
    const up = (e: KeyboardEvent) => {
      if (e.code === 'Space') space.current = false
    }
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    return () => {
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
    }
  }, [])

  // Wheel: pan, or zoom around the pointer. Not passive: the page never scrolls.
  useEffect(() => {
    const el = host.current
    if (!el) return
    const wheel = (e: WheelEvent) => {
      e.preventDefault()
      const q = props.current
      q.onInput()
      const r = el.getBoundingClientRect()
      const zoom = (e.ctrlKey || e.metaKey) !== q.scrollZooms
      const cam = camRef.current
      if (zoom) {
        const k = Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015))
        q.onCamera(zoomAt(cam, k, e.clientX - r.left, e.clientY - r.top, q.zRange))
      } else {
        const dx = e.shiftKey ? e.deltaY : e.deltaX
        const dy = e.shiftKey ? 0 : e.deltaY
        q.onCamera(clampPan({ ...cam, x: cam.x - dx, y: cam.y - dy }, q.layout.bounds, q.vp))
      }
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [])

  // Touch pinch: two pointers.
  const touches = useRef(new Map<number, { x: number; y: number }>())

  const toWorld = (cx: number, cy: number) => {
    const r = host.current!.getBoundingClientRect()
    const cam = camRef.current
    return { x: (cx - r.left - cam.x) / cam.z, y: (cy - r.top - cam.y) / cam.z }
  }

  const setD = (d: Drag | null) => {
    dragRef.current = d
    setDrag(d)
  }

  const onPointerDown = (e: RPointerEvent<HTMLDivElement>) => {
    if (e.pointerType === 'touch') touches.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (touches.current.size > 1) return
    const target = e.target as HTMLElement
    if (isTyping(target)) return
    const handle = target.closest<HTMLElement>('[data-drag]')
    p.onInput()
    pointer.current = { x: e.clientX, y: e.clientY }
    const panAnyway = e.button === 1 || space.current
    if (e.button !== 0 && !panAnyway) return
    // A plain press on an object is a click (it attaches it while you write):
    // no capture, so the object gets its click.
    if (!panAnyway && !e.shiftKey && handle?.dataset.drag === 'object') return
    host.current!.setPointerCapture(e.pointerId)
    if (panAnyway || (!e.shiftKey && (!handle || handle.dataset.drag === 'empty'))) {
      setD({ kind: 'pan', sx: e.clientX, sy: e.clientY, cam: camRef.current })
      return
    }
    if (e.shiftKey) {
      const w = toWorld(e.clientX, e.clientY)
      setD({ kind: 'select', sx: w.x, sy: w.y, x: w.x, y: w.y })
      return
    }
    const id = Number(handle!.dataset.section)
    const sl = p.layout.sections.get(id)
    if (!sl) return
    if (handle!.dataset.drag === 'title') {
      setD({ kind: 'move', id, px: e.clientX, py: e.clientY, x0: sl.rect.x, y0: sl.rect.y, x: sl.rect.x, y: sl.rect.y })
    } else if (handle!.dataset.drag?.startsWith('edge-')) {
      const s = p.sections.find((x) => x.id === id)!
      const minW = Math.max(240, s.columns * 180 + 32 + (s.columns - 1) * 12)
      setD({
        kind: 'size',
        id,
        edge: handle!.dataset.drag.slice(5),
        px: e.clientX,
        py: e.clientY,
        w0: sl.rect.w,
        h0: sl.rect.h,
        minW,
        minH: sl.contentH,
        w: sl.rect.w,
        h: sl.rect.h,
      })
    }
  }

  const step = (cx: number, cy: number) => {
    const d = dragRef.current
    if (!d) return
    const cam = camRef.current
    if (d.kind === 'pan') {
      p.onCamera(clampPan({ ...d.cam, x: d.cam.x + cx - d.sx, y: d.cam.y + cy - d.sy }, p.layout.bounds, p.vp))
    } else if (d.kind === 'select') {
      const w = toWorld(cx, cy)
      setD({ ...d, x: w.x, y: w.y })
    } else if (d.kind === 'move') {
      setD({ ...d, x: d.x0 + (cx - d.px) / cam.z, y: d.y0 + (cy - d.py) / cam.z })
    } else if (d.kind === 'size') {
      const w = d.edge.includes('e') ? Math.max(d.minW, d.w0 + (cx - d.px) / cam.z) : d.w0
      const h = d.edge.includes('s') ? Math.max(d.minH, d.h0 + (cy - d.py) / cam.z) : d.h0
      setD({ ...d, w, h })
    }
  }

  const onPointerMove = (e: RPointerEvent<HTMLDivElement>) => {
    if (e.pointerType === 'touch' && touches.current.has(e.pointerId)) {
      const before = [...touches.current.values()]
      touches.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
      const after = [...touches.current.values()]
      if (before.length === 2 && after.length === 2) {
        const dist = (a: typeof before) => Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y)
        const r = host.current!.getBoundingClientRect()
        const mx = (after[0].x + after[1].x) / 2 - r.left
        const my = (after[0].y + after[1].y) / 2 - r.top
        p.onCamera(zoomAt(camRef.current, dist(after) / Math.max(1, dist(before)), mx, my, p.zRange))
        return
      }
    }
    pointer.current = { x: e.clientX, y: e.clientY }
    step(e.clientX, e.clientY)
  }

  const finish = (e: RPointerEvent<HTMLDivElement>) => {
    touches.current.delete(e.pointerId)
    const d = dragRef.current
    setD(null)
    if (!d) return
    if (d.kind === 'select') {
      const box: Rect = { x: Math.min(d.sx, d.x), y: Math.min(d.sy, d.y), w: Math.abs(d.x - d.sx), h: Math.abs(d.y - d.sy) }
      const ids = new Set<number>()
      for (const [sid, sl] of p.layout.sections)
        for (const [oid, r] of sl.objects) {
          const a = { x: sl.rect.x + r.x, y: sl.rect.y + r.y, w: r.w, h: r.h }
          if (a.x < box.x + box.w && box.x < a.x + a.w && a.y < box.y + box.h && box.y < a.y + a.h && sid > 0) ids.add(oid)
        }
      p.onSelect(ids)
    } else if (d.kind === 'move') {
      if (Math.abs(d.x - d.x0) > 2 || Math.abs(d.y - d.y0) > 2) p.onMoveSection(d.id, snap(d.x), snap(d.y))
    } else if (d.kind === 'size') {
      if (Math.abs(d.w - d.w0) > 2 || Math.abs(d.h - d.h0) > 2) p.onSizeSection(d.id, snap(d.w), Math.max(snap(d.h), Math.ceil(d.minH / 10) * 10))
    }
  }

  // Edge auto-pan while moving or sizing: faster the deeper into the zone.
  useEffect(() => {
    if (!drag || (drag.kind !== 'move' && drag.kind !== 'size' && drag.kind !== 'select')) return
    let raf = 0
    const tick = () => {
      const r = host.current?.getBoundingClientRect()
      if (r) {
        const vx = edgeSpeed(pointer.current.x - r.left, r.width)
        const vy = edgeSpeed(pointer.current.y - r.top, r.height)
        if (vx || vy) {
          const cam = camRef.current
          const next = { ...cam, x: cam.x - vx, y: cam.y - vy }
          camRef.current = next
          props.current.onCamera(next)
          // The dragged thing keeps up with the pointer.
          const d = dragRef.current
          if (d?.kind === 'move') setD({ ...d, px: d.px - vx, py: d.py - vy })
          else if (d?.kind === 'size') setD({ ...d, px: d.px - vx, py: d.py - vy })
          step(pointer.current.x, pointer.current.y)
        }
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [drag?.kind])

  // Measure objects and the landing card: the layout is a function of heights.
  const measured = useRef(new Map<number, number>())
  const ro = useRef<ResizeObserver | null>(null)
  const pending = useRef(false)
  useLayoutEffect(() => {
    ro.current = new ResizeObserver((entries) => {
      let changed = false
      for (const en of entries) {
        const el = en.target as HTMLElement
        const id = Number(el.dataset.oid)
        const h = Math.round(el.offsetHeight)
        if (!Number.isNaN(id) && h > 0 && measured.current.get(id) !== h) {
          measured.current.set(id, h)
          changed = true
        }
      }
      if (changed && !pending.current) {
        pending.current = true
        requestAnimationFrame(() => {
          pending.current = false
          props.current.onHeights(new Map(measured.current))
        })
      }
    })
    return () => ro.current?.disconnect()
  }, [])
  const observe = (el: HTMLElement | null) => {
    if (el) ro.current?.observe(el)
  }
  const landingRef = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const el = landingRef.current
    if (!el) return
    const r = new ResizeObserver(() => props.current.onLanding({ w: el.offsetWidth, h: el.offsetHeight }))
    r.observe(el)
    return () => r.disconnect()
  }, [])

  const worldStyle: CSSProperties = {
    transform: `translate(${p.cam.x}px, ${p.cam.y}px) scale(${p.cam.z})`,
    transition: p.animate && !drag ? 'transform calc(var(--dur-cam) * var(--slow)) var(--ease-in-out)' : 'none',
  }

  const rectOf = (s: CanvasSection) => {
    const r = p.layout.sections.get(s.id)!.rect
    if (drag?.kind === 'move' && drag.id === s.id) return { ...r, x: drag.x, y: drag.y }
    if (drag?.kind === 'size' && drag.id === s.id) return { ...r, w: drag.w, h: drag.h }
    return r
  }

  return (
    <div
      ref={host}
      className={`cj-canvas${drag?.kind === 'pan' ? ' is-panning' : ''}${p.temps.length ? ' has-temp' : ''}`}
      data-drag="empty"
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={finish}
      onPointerCancel={finish}
      onContextMenu={(e) => e.preventDefault()}
      onAuxClick={(e) => e.preventDefault()}
      style={{ backgroundPosition: `${p.cam.x}px ${p.cam.y}px`, backgroundSize: `${20 * p.cam.z}px ${20 * p.cam.z}px` }}
    >
      <div className="cj-world" style={worldStyle} key={p.canvas.node.id}>
        <svg className="cj-connectors" aria-hidden="true">
          {p.layout.connectors.map((c, i) => {
            const mx = (c.from.x + c.to.x) / 2
            return <path key={i} d={`M${c.from.x},${c.from.y} C${mx},${c.from.y} ${mx},${c.to.y} ${c.to.x},${c.to.y}`} />
          })}
        </svg>
        <div className={`cj-placed${p.ringed === -1 ? ' is-ringed' : ''}`} style={{ left: p.layout.landing.x, top: p.layout.landing.y }}>
          <LandingCard
            ref={landingRef}
            landing={p.canvas.landing}
            sections={p.sections}
            connected={p.connected}
            onIndex={p.onIndex}
            onPart={p.ctx.onEnter}
            onCta={p.onCta}
          />
        </div>
        {p.sections.map((s) => {
          const sl = p.layout.sections.get(s.id)
          if (!sl) return null
          const r = rectOf(s)
          return (
            <section
              key={s.id}
              className={`cj-section${s.fog ? ' is-fog' : ''}${p.ringed === s.id ? ' is-focus' : ''}${s.h !== null ? ' is-sized' : ''}`}
              style={{ left: r.x, top: r.y, width: r.w, height: r.h }}
              aria-label={s.title}
              data-drag="empty"
            >
              <div className="cj-section-chip" data-drag="title" data-section={s.id} title="Drag to move">
                {s.signal && <Glyph tone={s.signal.tone} />}
                <span className="cj-section-title"><SafeText text={s.title} /></span>
                {s.sub && <span className="cj-section-sub"><SafeText text={s.sub} /></span>}
              </div>
              <div className="cj-section-body" data-drag="empty">
                {s.objects.map((o) => {
                  const or = sl.objects.get(o.id)
                  if (!or) return null
                  return (
                    <ObjectView
                      key={o.id}
                      obj={o}
                      rect={or}
                      ctx={p.ctx}
                      selected={p.selected.has(o.id) || p.attached.has(o.id)}
                      arriving={p.arriving.has(o.id)}
                      agent={p.agentAt === o.id}
                      observe={observe}
                      onClick={p.onObject}
                    />
                  )
                })}
              </div>
              {sl.folded.length > 0 && (
                <div className="cj-fold">
                  <span>+{sl.folded.length} {sl.folded.length === 1 ? 'object' : 'objects'} · sized by you</span>
                  <button type="button" className="cj-btn is-quiet" onPointerDown={(e) => e.stopPropagation()} onClick={() => p.onGrow(s.id)}>
                    Grow to fit
                  </button>
                </div>
              )}
              {!s.fog && (
                <>
                  <span className="cj-edge is-e" data-drag="edge-e" data-section={s.id} />
                  <span className="cj-edge is-s" data-drag="edge-s" data-section={s.id} />
                  <span className="cj-edge is-se" data-drag="edge-se" data-section={s.id} />
                </>
              )}
            </section>
          )
        })}
        {p.nodes.map((n) => {
          const r = p.layout.nodes.get(n.id)
          if (!r) return null
          return (
            <div key={n.id} className="cj-placed" style={{ left: r.x, top: r.y, width: r.w, height: r.h }} data-drag="object">
              <NodeCard card={n} onEnter={p.ctx.onEnter} />
            </div>
          )
        })}
        {p.temps.map(({ section: s, layout: sl, widget }) => (
          <section
            key={s.id}
            className="cj-section is-temp"
            style={{ left: sl.rect.x, top: sl.rect.y, width: sl.rect.w, height: sl.rect.h }}
            aria-label={`${s.title} (temporary)`}
            data-drag="object"
          >
            <div className="cj-section-chip is-temp">
              <span className="cj-section-title"><SafeText text={s.title} /></span>
              <span className="cj-section-sub">
                temporary{widget ? <> · opened by <SafeText text={widget} /></> : null} · Esc closes it
              </span>
              <button type="button" className="cj-btn is-small is-ink" onPointerDown={(e) => e.stopPropagation()} onClick={() => p.onKeepTemp(s.id)}>
                Keep on canvas
              </button>
              <button type="button" className="cj-iconbtn" aria-label="Close" onPointerDown={(e) => e.stopPropagation()} onClick={() => p.onCloseTemp(s.id)}>
                ×
              </button>
            </div>
            <div className="cj-section-body">
              {s.objects.map((o) => {
                const or = sl.objects.get(o.id)
                if (!or) return null
                return (
                  <ObjectView key={o.id} obj={o} rect={or} ctx={p.ctx} selected={p.attached.has(o.id)} arriving={false} agent={false} observe={observe} onClick={p.onObject} />
                )
              })}
            </div>
          </section>
        ))}
        {drag?.kind === 'select' && (
          <div
            className="cj-selectbox"
            style={{ left: Math.min(drag.sx, drag.x), top: Math.min(drag.sy, drag.y), width: Math.abs(drag.x - drag.sx), height: Math.abs(drag.y - drag.sy) }}
          />
        )}
      </div>
    </div>
  )
}

function ObjectView({
  obj,
  rect,
  ctx,
  selected,
  arriving,
  agent,
  observe,
  onClick,
}: {
  obj: CanvasObject
  rect: Rect
  ctx: BlockContext
  selected: boolean
  arriving: boolean
  agent: boolean
  observe: (el: HTMLElement | null) => void
  onClick: (id: number) => void
}) {
  const spec = blockFor(obj.block)
  const Block = spec.render
  const ring = ringOf(obj, selected)
  const frame = spec.frame ?? 'card'
  return (
    <div
      ref={observe}
      data-oid={obj.id}
      data-block={obj.block}
      data-drag="object"
      className={`cj-obj is-${frame}${ring ? ` ring-${ring}` : ''}${arriving ? ' is-arriving' : ''}`}
      style={{ left: rect.x, top: rect.y, width: rect.w }}
      onClick={() => onClick(obj.id)}
    >
      {agent && <span className="cj-agentmark" aria-label="Claude Code is here" />}
      <Block obj={obj} ctx={ctx} />
      {obj.fresh && ring === 'fresh' && <div className="cj-fresh">added by Claude Code · {timeAgo(obj.fresh.time, ctx.now)}</div>}
    </div>
  )
}
