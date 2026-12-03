/**
 * A floating window: drag it by its header, minimise it to a pill, close it
 * if it can be closed. The last one touched is on top. Its place and
 * minimised state are remembered per window in this browser (guarded).
 * Opening something in a window (a new `reveal` value) restores it if it was
 * minimised and brings it to the front.
 */
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { CloseIcon } from '../ui/bits'

interface Place {
  left: number
  top: number
  min: boolean
}

let zTop = 14
const nextZ = () => ++zTop

/** The window's place when its pill at `pill` opens: it keeps its foot. */
function restored(pill: { left: number; top: number }, width: number, height: number | undefined): Place {
  const vw = window.innerWidth
  const vh = window.innerHeight
  const h = Math.min(height ?? 400, vh - 76)
  const lower = pill.top > vh / 2
  const right = pill.left > vw / 2
  return {
    left: right ? pill.left + 260 - Math.min(width, vw - 16) : pill.left,
    top: lower ? pill.top + 44 - h : pill.top,
    min: false,
  }
}

function load(key: string): Place | null {
  try {
    const v = JSON.parse(window.localStorage.getItem(key) ?? 'null')
    if (v && typeof v.left === 'number' && typeof v.top === 'number' && typeof v.min === 'boolean') return v
  } catch {
    // storage unavailable or bad data
  }
  return null
}

function save(key: string, p: Place) {
  try {
    window.localStorage.setItem(key, JSON.stringify(p))
  } catch {
    // a per-viewer convenience only
  }
}

export function FloatingWindow({
  storeKey,
  title,
  icon,
  meta,
  pill,
  width,
  height,
  at,
  minimised = false,
  reveal,
  onClose,
  children,
}: {
  storeKey: string
  title: string
  icon?: ReactNode
  /** Shown after the title in the header. */
  meta?: ReactNode
  /** The minimised pill's text after the title ("My issue · 4 messages"). */
  pill?: string
  width: number
  height?: number
  /** Default position: from the viewport's right/bottom edges when negative. */
  at: { left?: number; right?: number; top?: number; bottom?: number }
  minimised?: boolean
  /** What the window shows (a record id): when it changes, the window opens and comes to the front. */
  reveal?: string | number
  onClose?: () => void
  children: ReactNode
}) {
  const initial = (): Place => {
    const saved = load(storeKey)
    if (saved) return reveal !== undefined && saved.min ? restored(saved, width, height) : saved
    const vw = window.innerWidth
    const vh = window.innerHeight
    const h = height ?? 400
    return {
      left: at.left ?? vw - (minimised ? 260 : width) - (at.right ?? 20),
      top: at.top ?? vh - (minimised ? 44 : h) - (at.bottom ?? 20),
      min: minimised,
    }
  }
  const [place, setPlace] = useState<Place>(initial)
  const [z, setZ] = useState(nextZ)
  const [shownFor, setShownFor] = useState(reveal)
  if (reveal !== shownFor) {
    // Something new was opened in this window: show it, on top.
    setShownFor(reveal)
    if (reveal !== undefined) {
      setZ(nextZ())
      if (place.min) setPlace(restored(place, width, height))
    }
  }
  const drag = useRef<{ x: number; y: number; start: Place } | null>(null)
  const [, force] = useState(0)

  useEffect(() => {
    const onResize = () => force((n) => n + 1)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const vw = window.innerWidth
  const vh = window.innerHeight
  const w = place.min ? undefined : Math.min(width, vw - 16)
  const shown = {
    left: Math.max(8, Math.min(place.left, vw - (place.min ? 240 : (w ?? 240)) - 8)),
    top: Math.max(64, Math.min(place.top, vh - (place.min ? 44 : 120))),
  }
  const update = (p: Place) => {
    setPlace(p)
    save(storeKey, p)
  }
  const raise = () => setZ(nextZ())
  // A pill wider than planned (a long title) is pulled back inside the window.
  const pillRef = useRef<HTMLButtonElement>(null)
  const [pillShift, setPillShift] = useState(0)
  useLayoutEffect(() => {
    const el = pillRef.current
    if (!el) return
    const over = shown.left + el.offsetWidth - (vw - 8)
    setPillShift(over > 0 ? over : 0)
  }, [shown.left, vw, title, pill, place.min])

  if (place.min)
    return (
      <button
        type="button"
        ref={pillRef}
        className="window-pill"
        style={{ left: shown.left - pillShift, top: shown.top, zIndex: z }}
        onClick={() => {
          // A pill in the lower half opens upwards, so the window keeps its foot.
          update(restored(shown, width, height))
          raise()
        }}
        aria-label={`Open ${title}`}
      >
        {icon}
        <strong>{title}</strong>
        {pill && <span className="faint">· {pill}</span>}
      </button>
    )

  return (
    <section
      className="window"
      style={{ left: shown.left, top: shown.top, width: w, height: height ? Math.min(height, vh - shown.top - 12) : undefined, zIndex: z }}
      aria-label={title}
      onPointerDownCapture={raise}
    >
      <header
        className="window-head"
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).closest('button')) return
          e.currentTarget.setPointerCapture(e.pointerId)
          drag.current = { x: e.clientX, y: e.clientY, start: { ...place, ...shown } }
        }}
        onPointerMove={(e) => {
          const d = drag.current
          if (!d) return
          setPlace({ ...d.start, left: d.start.left + e.clientX - d.x, top: d.start.top + e.clientY - d.y })
        }}
        onPointerUp={() => {
          if (!drag.current) return
          drag.current = null
          update({ ...place, ...shown })
        }}
      >
        <span className="grip" aria-hidden="true">⠿</span>
        {icon}
        <h2>{title}</h2>
        {meta}
        <button
          type="button"
          className="icon-btn"
          aria-label={`Minimise ${title}`}
          onClick={() => {
            // A window in the lower half keeps its foot: the pill sits where it ended.
            const el = document.activeElement?.closest('.window') as HTMLElement | null
            const h = el?.offsetHeight ?? 0
            const lower = shown.top + h / 2 > vh / 2
            const right = shown.left + (w ?? 0) / 2 > vw / 2
            update({
              left: right ? shown.left + (w ?? 0) - 260 : shown.left,
              top: lower ? shown.top + h - 44 : shown.top,
              min: true,
            })
          }}
        >
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
            <path d="M2 9h8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </button>
        {onClose && (
          <button type="button" className="icon-btn" aria-label={`Close ${title}`} onClick={onClose}>
            <CloseIcon />
          </button>
        )}
      </header>
      <div className="window-body">{children}</div>
    </section>
  )
}
