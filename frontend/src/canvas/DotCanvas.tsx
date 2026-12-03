/**
 * The dot field: one <canvas> at 2x under the nodes (see draw() in
 * docs/design/html/CjBuild.dc.html). Dots darken under a dragged card and
 * under its landing spot; something new landing sends a small ripple. It
 * only redraws while something moves.
 */
import { useEffect, useRef } from 'react'
import type { Rect } from './geometry'

export interface Ripple {
  x: number
  y: number
  key: string
}

const reduced = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

interface Scene {
  width: number
  height: number
  foot: Rect | null
  waves: { x: number; y: number; t0: number }[]
}

function drawScene(cv: HTMLCanvasElement, scene: Scene): boolean {
  const ctx = cv.getContext('2d')
  if (!ctx) return false
  const { width, height, foot: F } = scene
  ctx.setTransform(2, 0, 0, 2, 0, 0)
  ctx.clearRect(0, 0, width, height)
  const now = performance.now()
  scene.waves = scene.waves.filter((w) => now - w.t0 < 1400)
  const W = scene.waves
  for (let y = 10; y < height; y += 20)
    for (let x = 10; x < width; x += 20) {
      let a = 0.085
      let r = 1
      let dx = 0
      let dy = 0
      for (const w of W) {
        const t = now - w.t0
        const ddx = x - w.x
        const ddy = y - w.y
        const d = Math.sqrt(ddx * ddx + ddy * ddy) || 1
        if (d > 360) continue
        const off = d - t * 0.42
        const dec = Math.max(0, 1 - t / 1300) * Math.max(0, 1 - d / 360)
        const A = Math.max(0, 1 - Math.abs(off) / 40) * dec
        if (A <= 0) continue
        const s = Math.sin((off / 40) * Math.PI) * A * 5
        dx += (ddx / d) * s
        dy += (ddy / d) * s
        a += 0.5 * A
        r += A
      }
      if (F && x > F.x && x < F.x + F.w && y > F.y && y < F.y + F.h) {
        a = Math.max(a, 0.6)
        r = Math.max(r, 1.9)
      }
      ctx.fillStyle = `rgba(20,20,20,${a.toFixed(3)})`
      ctx.beginPath()
      ctx.arc(x + dx, y + dy, r, 0, 6.2832)
      ctx.fill()
    }
  return W.length > 0
}

export function DotCanvas({
  width,
  height,
  foot,
  ripples,
  dim,
}: {
  width: number
  height: number
  /** Where a dragged card would land: the dots under it darken. */
  foot: Rect | null
  ripples: Ripple[]
  dim: boolean
}) {
  const ref = useRef<HTMLCanvasElement>(null)
  const scene = useRef<Scene>({ width, height, foot, waves: [] })
  const seen = useRef<Set<string>>(new Set())
  const frame = useRef<number | null>(null)

  useEffect(() => {
    const s = scene.current
    s.width = width
    s.height = height
    s.foot = foot
    const now = performance.now()
    for (const r of ripples)
      if (!seen.current.has(r.key)) {
        seen.current.add(r.key)
        if (!reduced()) s.waves.push({ x: r.x, y: r.y, t0: now })
      }
    const tick = () => {
      const cv = ref.current
      frame.current = cv && drawScene(cv, s) ? requestAnimationFrame(tick) : null
    }
    if (frame.current === null) tick()
  }, [width, height, foot, ripples])

  useEffect(
    () => () => {
      if (frame.current !== null) cancelAnimationFrame(frame.current)
    },
    [],
  )

  return (
    <canvas
      ref={ref}
      className={`dots${dim ? ' is-dim' : ''}`}
      width={width * 2}
      height={height * 2}
      style={{ width, height }}
      aria-hidden="true"
    />
  )
}
