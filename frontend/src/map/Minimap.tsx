/**
 * The minimap: a silhouette of the canvas, no text (tooltips on hover):
 * light shapes for sections, grey for objects, ink diamonds for nodes,
 * signal dots at a minimum size, and the agent's dot. A thin outline marks
 * the viewport, hidden when the whole canvas is in view. Drag pans 1:1,
 * click jumps (animated), scroll zooms the minimap only. ⤢ opens the full map.
 */
import { useRef, useState, type PointerEvent as RPointerEvent, type WheelEvent as RWheelEvent } from 'react'
import type { CanvasSection, CanvasNodeCard } from '../api/types'
import { contains, visibleWorld, type Camera, type Viewport } from '../canvas/camera'
import type { Layout, Rect } from '../canvas/layout'

export interface SilhouetteProps {
  layout: Layout
  sections: CanvasSection[]
  nodes: CanvasNodeCard[]
  /** Draw section headings and alerts (the full map's Canvas tab). */
  headings?: boolean
  onPick?: (section: number | null, node: number | null) => void
}

const pad = (r: Rect, k: number): Rect => ({ x: r.x - r.w * k, y: r.y - r.h * k, w: r.w * (1 + 2 * k), h: r.h * (1 + 2 * k) })

/** The silhouette in world coordinates (an SVG viewBox scales it). */
export function Silhouette({ layout, sections, nodes, headings, onPick, unit }: SilhouetteProps & { unit: number }) {
  const dot = 3 * unit
  return (
    <>
      <rect className="cj-sil-landing" {...rect(layout.landing)} rx={10} onClick={() => onPick?.(-1, null)}>
        <title>Start here</title>
      </rect>
      {sections.map((s) => {
        const sl = layout.sections.get(s.id)
        if (!sl) return null
        const r = sl.rect
        return (
          <g key={s.id} className="cj-sil-section" onClick={() => onPick?.(s.id, null)}>
            <title>{s.title}</title>
            <rect className="cj-sil-box" {...rect(r)} rx={18} />
            {[...sl.objects.values()].map((o, i) => (
              <rect key={i} className="cj-sil-object" x={r.x + o.x} y={r.y + o.y} width={o.w} height={Math.min(o.h, r.h - o.y - 8)} rx={8} />
            ))}
            {s.signal && s.signal.tone !== 'changed' && (
              <circle className={`cj-sil-dot is-${s.signal.tone}`} cx={r.x + r.w - 6 * unit} cy={r.y + 6 * unit} r={dot} />
            )}
            {headings && (
              <text className="cj-sil-heading" x={r.x} y={r.y - 14 * unit} fontSize={15 * unit}>
                {s.signal && s.signal.tone !== 'changed' ? '● ' : ''}
                {s.title}
              </text>
            )}
          </g>
        )
      })}
      {nodes.map((n) => {
        const r = layout.nodes.get(n.id)
        if (!r) return null
        const cx = r.x + r.w / 2
        const cy = r.y + r.h / 2
        const d = 3.5 * unit
        return (
          <g key={n.id} className="cj-sil-node" onClick={() => onPick?.(null, n.id)}>
            <title>{n.title}</title>
            <path d={`M${cx},${cy - d} L${cx + d},${cy} L${cx},${cy + d} L${cx - d},${cy} Z`} />
            {n.signal && n.signal !== 'changed' && <circle className={`cj-sil-dot is-${n.signal}`} cx={cx + d * 2.2} cy={cy} r={dot} />}
          </g>
        )
      })}
    </>
  )
}

const rect = (r: Rect) => ({ x: r.x, y: r.y, width: r.w, height: r.h })

export function Minimap({
  layout,
  sections,
  nodes,
  cam,
  vp,
  narrow,
  scrollZooms,
  onScrollZooms,
  onPan,
  onJump,
  onZoomStep,
  onWhole,
  onStart,
  onExpand,
  blip,
}: {
  /** Where the agent acts on this canvas: a pulsing dot and a blip. */
  blip?: Rect | null
  layout: Layout
  sections: CanvasSection[]
  nodes: CanvasNodeCard[]
  cam: Camera
  vp: Viewport
  narrow: boolean
  scrollZooms: boolean
  onScrollZooms: (on: boolean) => void
  /** Move the camera so world point (x, y) is centred, 1:1 (no easing). */
  onPan: (x: number, y: number) => void
  onJump: (x: number, y: number) => void
  onZoomStep: (k: number) => void
  onWhole: () => void
  onStart: () => void
  onExpand: () => void
}) {
  const W = narrow ? 280 : 380
  const H = narrow ? 176 : 236
  const [mz, setMz] = useState(1)
  const [centre, setCentre] = useState<{ x: number; y: number } | null>(null)
  const svg = useRef<SVGSVGElement>(null)
  const dragging = useRef<{ moved: boolean } | null>(null)
  const base = pad(layout.bounds, 0.06)
  // The minimap's own zoom: around its centre (or where you scrolled).
  const c = centre ?? { x: base.x + base.w / 2, y: base.y + base.h / 2 }
  const aspect = W / H
  let vw = base.w / mz
  let vh = base.h / mz
  if (vw / vh > aspect) vh = vw / aspect
  else vw = vh * aspect
  const view = { x: c.x - vw / 2, y: c.y - vh / 2, w: vw, h: vh }
  const seen = visibleWorld(cam, vp)
  const whole = contains(seen, layout.bounds)
  const unit = vw / W

  const toWorld = (e: { clientX: number; clientY: number }) => {
    const r = svg.current!.getBoundingClientRect()
    return { x: view.x + ((e.clientX - r.left) / r.width) * view.w, y: view.y + ((e.clientY - r.top) / r.height) * view.h }
  }
  const down = (e: RPointerEvent<SVGSVGElement>) => {
    svg.current!.setPointerCapture(e.pointerId)
    dragging.current = { moved: false }
  }
  const move = (e: RPointerEvent<SVGSVGElement>) => {
    if (!dragging.current) return
    dragging.current.moved = true
    const w = toWorld(e)
    onPan(w.x, w.y)
  }
  const up = (e: RPointerEvent<SVGSVGElement>) => {
    const d = dragging.current
    dragging.current = null
    if (d && !d.moved) {
      const w = toWorld(e)
      onJump(w.x, w.y)
    }
  }
  const wheel = (e: RWheelEvent<SVGSVGElement>) => {
    const k = Math.exp(-e.deltaY * 0.002)
    const nz = Math.min(8, Math.max(1, mz * k))
    const w = toWorld(e)
    // Keep the point under the pointer still.
    setCentre({ x: w.x - (w.x - c.x) * (mz / nz), y: w.y - (w.y - c.y) * (mz / nz) })
    setMz(nz)
  }

  return (
    <div className={`cj-minimap${narrow ? ' is-narrow' : ''}`} aria-label="Minimap">
      <svg
        ref={svg}
        className="cj-minimap-svg"
        width={W}
        height={H}
        viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onWheel={wheel}
        role="img"
        aria-label="The canvas from above"
      >
        <Silhouette layout={layout} sections={sections} nodes={nodes} unit={unit} />
        {blip && (
          <g className="cj-blip" aria-hidden="true">
            <circle cx={blip.x + blip.w / 2} cy={blip.y + blip.h / 2} r={5 * unit} className="cj-blip-ring" />
            <circle cx={blip.x + blip.w / 2} cy={blip.y + blip.h / 2} r={3 * unit} className="cj-blip-dot" />
          </g>
        )}
        <rect className={`cj-minimap-view${whole ? ' is-hidden' : ''}`} {...rect(seen)} strokeWidth={1.5 * unit} rx={4 * unit} />
      </svg>
      <button type="button" className="cj-minimap-expand" onClick={onExpand} aria-label="Full map (M)" title="Full map · M">
        ⤢
      </button>
      <div className="cj-minimap-foot">
        <button type="button" className="cj-zoombtn" aria-label="Zoom out" onClick={() => onZoomStep(1 / 1.25)}>
          −
        </button>
        <span className="cj-zoomval" aria-live="polite">{Math.round(cam.z * 100)}%</span>
        <button type="button" className="cj-zoombtn" aria-label="Zoom in" onClick={() => onZoomStep(1.25)}>
          +
        </button>
        <button type="button" className="cj-btn is-small" onClick={onWhole}>
          Whole canvas
        </button>
        <button type="button" className="cj-btn is-small" onClick={onStart}>
          Start here
        </button>
        <label className="cj-switch">
          Scroll zooms
          <input type="checkbox" role="switch" checked={scrollZooms} onChange={(e) => onScrollZooms(e.target.checked)} />
          <span className="cj-switch-track" aria-hidden="true" />
        </label>
      </div>
    </div>
  )
}
