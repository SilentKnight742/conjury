/**
 * The one frame (rules.md section 1): header, the canvas of the layer you
 * are at (with its minimap and the full map), the rails and the dock.
 * Everything else is state on top of it. The canvas is laid out here from
 * the API's stored intent and the measured heights; the minimap and the
 * full map read the same layout.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { api } from '../api/client'
import type { CanvasSection, LayerCanvas, SpaceStatus } from '../api/types'
import type { BlockContext } from '../blocks/blocks'
import { blockFor } from '../blocks/registry'
import { centreOn, clampPan, contains, fitCamera, visibleWorld, zBounds, zoomAt, type Camera, type Viewport } from '../canvas/camera'
import { layout as computeLayout, type Rect } from '../canvas/layout'
import { World } from '../canvas/World'
import { FullMap, type MapTab } from '../map/FullMap'
import { Minimap } from '../map/Minimap'
import { BUSY_MS } from '../live/pill'
import { Dock, Header, LeftRail, RightRail, type AgentState } from './Chrome'
import { isTypingTarget, keyAction } from './keys'

const HEADER_H = 56
const RING_MS = 1800 + 240
/** Where the landing card sits when you arrive: clear of the left rail. */
const ARRIVE_X = 104

function viewport(): Viewport {
  return { w: window.innerWidth, h: Math.max(200, window.innerHeight - HEADER_H) }
}

function agentState(status: SpaceStatus, now: number): AgentState {
  // "Disconnected mid-work" (S2Lost) needs a task to be mid-way: G3.5b.
  if (!status.agent.connected) return 'none'
  if (status.last_agent_write && now - status.last_agent_write < BUSY_MS) return 'working'
  return 'idle'
}

function summaryLine(c: LayerCanvas, repo: string | undefined, isRoot: boolean): string {
  const objects = c.sections.reduce((n, s) => n + s.objects.length, 0)
  const map = c.sections.some((s) => s.objects.some((o) => o.block === 'map'))
  const sections = c.sections.length - (map ? 1 : 0)
  const name = isRoot && repo ? repo.replace(/^https?:\/\/github\.com\//, '').replace(/\/$/, '') : c.node.title
  let line = `${name} · ${sections} ${sections === 1 ? 'section' : 'sections'}, ${objects} ${objects === 1 ? 'object' : 'objects'}`
  if (map) line += ', and the MAP'
  else if (c.nodes.length) line += `, ${c.nodes.length} ${c.nodes.length === 1 ? 'part' : 'parts'} to go into`
  return line
}

export function Frame({ space, node, status }: { space: number; node: number; status: SpaceStatus }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const canvasQ = useQuery({ queryKey: ['layer-canvas', node], queryFn: () => api.layerCanvas(node) })
  const layerQ = useQuery({ queryKey: ['layer', node], queryFn: () => api.layer(node) })
  const railsQ = useQuery({ queryKey: ['rails', node], queryFn: () => api.rails(node) })
  const [vp, setVp] = useState<Viewport>(viewport)
  const [heights, setHeights] = useState<Map<number, number>>(new Map())
  const [landing, setLanding] = useState<{ w: number; h: number } | null>(null)
  const [cam, setCam] = useState<Camera | null>(null)
  const [animate, setAnimate] = useState(false)
  const [ringed, setRinged] = useState<number | null>(null)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [scrollZooms, setScrollZooms] = useState(() => {
    try {
      return localStorage.getItem('conjury.scrollZooms') === '1'
    } catch {
      return false
    }
  })
  const mapTab = (params.get('map') as MapTab | null) ?? null
  const setMap = useCallback(
    (tab: MapTab | null) =>
      setParams(
        (p) => {
          const next = new URLSearchParams(p)
          if (tab) next.set('map', tab)
          else next.delete('map')
          return next
        },
        { replace: true },
      ),
    [setParams],
  )

  useEffect(() => {
    const r = () => setVp(viewport())
    window.addEventListener('resize', r)
    return () => window.removeEventListener('resize', r)
  }, [])

  // What the agent added stops being fresh once you leave the layer.
  useEffect(() => () => void api.seen(node).catch(() => undefined), [node])

  const canvas = canvasQ.data
  const isRoot = node === space
  const gap = canvas?.node.kind === 'code.repo' || isRoot ? 200 : 220
  const sections: CanvasSection[] = useMemo(() => (canvas?.sections ?? []).filter((s) => !s.temporary), [canvas])
  const nodeCards = useMemo(() => (canvas?.nodes ?? []).filter((n) => n.placed), [canvas])
  const lay = useMemo(() => {
    if (!canvas) return null
    const h = new Map<number, number>()
    for (const s of sections) for (const o of s.objects) h.set(o.id, heights.get(o.id) ?? blockFor(o.block).estimate(o))
    return computeLayout({
      landing: landing ?? { w: 560, h: 480 },
      sections: sections.map((s) => ({ ...s, objects: s.objects.map((o) => o.id) })),
      nodes: nodeCards,
      heights: h,
      fallback: 90,
      gap,
    })
  }, [canvas, sections, nodeCards, heights, landing, gap])
  const zRange = useMemo<[number, number]>(() => (lay ? zBounds(lay.bounds, vp) : [0.1, 1.6]), [lay, vp])

  // Where you arrive: the landing card (or ?cam=far / mid for a fixed view),
  // until the first input moves the camera.
  const arrival = useMemo<Camera | null>(() => {
    if (!lay || !landing) return null
    const how = params.get('cam')
    if (how === 'far') return fitCamera(lay.bounds, vp)
    if (how === 'mid') return centreOn(lay.landing, vp, Math.max(zRange[0], 0.5))
    // The landing card just right of the left rail, near the top; what is
    // beside it fills the rest of the screen.
    const z = Math.max(zRange[0], Math.min(1, (vp.h - 140) / lay.landing.h))
    const only = lay.bounds.w <= lay.landing.w + 1
    if (only) return centreOn(lay.landing, vp, z)
    return { x: ARRIVE_X - lay.landing.x * z, y: Math.max(40, (vp.h - lay.landing.h * z) / 2 - 60) - lay.landing.y * z, z }
  }, [lay, landing, vp, zRange, params])
  const camNow = cam ?? arrival

  const input = useCallback(() => {
    setAnimate(false)
    setCam((c) => c ?? arrival)
  }, [arrival])
  const ring = useCallback((id: number) => {
    setRinged(id)
    window.setTimeout(() => setRinged((r) => (r === id ? null : r)), RING_MS)
  }, [])
  /** An asked-for camera move: animated, unless the target is in view. */
  const flyTo = useCallback(
    (r: Rect, ringId: number) => {
      if (!camNow) return
      const seen = visibleWorld(camNow, vp)
      if (!contains(seen, r)) {
        const z = Math.max(zRange[0], Math.min(camNow.z, (vp.w - 200) / r.w, (vp.h - 160) / r.h, 1))
        setAnimate(true)
        setCam(centreOn(r, vp, z))
      }
      ring(ringId)
    },
    [camNow, vp, zRange, ring],
  )

  const goTo = useCallback(
    (id: number) => {
      void api.enter(id).catch(() => undefined)
      setSelected(new Set())
      navigate(id === space ? `/spaces/${space}` : `/spaces/${space}/at/${id}`)
    },
    [navigate, space],
  )
  const trail = useMemo(() => layerQ.data?.trail ?? [], [layerQ.data])
  const up = useCallback(() => {
    if (trail.length > 1) goTo(trail[trail.length - 2].id)
  }, [trail, goTo])

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const a = keyAction(e, { typing: isTypingTarget(e.target), mapOpen: mapTab !== null, selection: selected.size > 0 })
      if (!a) return
      e.preventDefault()
      if (a === 'up') up()
      else if (a === 'map') setMap(mapTab ? null : 'map')
      else if (a === 'close-map') setMap(null)
      else if (a === 'clear') setSelected(new Set())
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [mapTab, selected, up, setMap])

  const patchSection = (id: number, patch: Partial<CanvasSection>) =>
    qc.setQueryData<LayerCanvas>(['layer-canvas', node], (c) =>
      c ? { ...c, sections: c.sections.map((s) => (s.id === id ? { ...s, ...patch } : s)) } : c,
    )
  const moveSection = useMutation({
    mutationFn: ({ id, change }: { id: number; change: Parameters<typeof api.moveSection>[1] }) => api.moveSection(id, change),
    onSettled: () => qc.invalidateQueries({ queryKey: ['layer-canvas', node] }),
  })
  const send = (text: string) => api.send(node, text)

  const ctx: BlockContext = useMemo(
    () => ({ now: canvas?.now ?? 0, onEnter: goTo, onFullMap: () => setMap('map') }),
    [canvas?.now, goTo, setMap],
  )

  if (canvasQ.error) {
    return (
      <div className="cj-frame">
        <main className="cj-error" role="alert">
          <h1>Can't open this layer</h1>
          <p>{String((canvasQ.error as Error).message)}</p>
          <button type="button" className="cj-btn" onClick={() => navigate(`/spaces/${space}`)}>
            Back to the root
          </button>
        </main>
      </div>
    )
  }
  const agent = agentState(status, status.now)
  const connected = status.agent.connected
  const narrow = vp.w < 1360

  return (
    <div className={`cj-frame${mapTab ? ' has-map' : ''}`}>
      <Header
        trail={trail}
        summary={canvas ? summaryLine(canvas, status.brief.repo, isRoot) : ''}
        agent={agent}
        onTrail={goTo}
        onUp={up}
      />
      <main className="cj-stage">
        {canvas && lay && (
          <World
            canvas={canvas}
            sections={sections}
            layout={lay}
            cam={camNow ?? { x: -99999, y: 0, z: 1 }}
            animate={animate}
            vp={vp}
            zRange={zRange}
            scrollZooms={scrollZooms}
            connected={connected}
            ringed={ringed}
            selected={selected}
            ctx={ctx}
            onCamera={setCam}
            onSelect={setSelected}
            onHeights={setHeights}
            onLanding={setLanding}
            onIndex={(id) => {
              const r = lay.sections.get(id)?.rect
              if (r) flyTo(r, id)
            }}
            onCta={(kind) => {
              if (kind === 'read') void send(`Read ${canvas.node.title}`)
              else window.dispatchEvent(new KeyboardEvent('keydown', { key: '/' }))
            }}
            onMoveSection={(id, x, y) => {
              patchSection(id, { x, y })
              moveSection.mutate({ id, change: { x, y } })
            }}
            onSizeSection={(id, w, h) => {
              patchSection(id, { w, h })
              moveSection.mutate({ id, change: { w, h } })
            }}
            onGrow={(id) => {
              patchSection(id, { w: null, h: null })
              moveSection.mutate({ id, change: { grow: true } })
            }}
            onInput={input}
          />
        )}
        <LeftRail />
        <RightRail rails={railsQ.data} />
        {canvas && lay && camNow && (
          <Minimap
            layout={lay}
            sections={sections}
            nodes={nodeCards}
            cam={camNow}
            vp={vp}
            narrow={narrow}
            scrollZooms={scrollZooms}
            onScrollZooms={(on) => {
              setScrollZooms(on)
              try {
                localStorage.setItem('conjury.scrollZooms', on ? '1' : '0')
              } catch {
                // private window: it just isn't remembered
              }
            }}
            onPan={(x, y) => {
              setAnimate(false)
              setCam(clampPan({ ...camNow, x: vp.w / 2 - x * camNow.z, y: vp.h / 2 - y * camNow.z }, lay.bounds, vp))
            }}
            onJump={(x, y) => {
              setAnimate(true)
              setCam(clampPan({ ...camNow, x: vp.w / 2 - x * camNow.z, y: vp.h / 2 - y * camNow.z }, lay.bounds, vp))
            }}
            onZoomStep={(k) => {
              setAnimate(true)
              setCam(zoomAt(camNow, k, vp.w / 2, vp.h / 2, zRange))
            }}
            onWhole={() => {
              setAnimate(true)
              setCam(fitCamera(lay.bounds, vp))
            }}
            onStart={() => flyTo(lay.landing, -1)}
            onExpand={() => setMap('canvas')}
          />
        )}
        <Dock layer={canvas?.node.title ?? ''} connected={connected} onSend={send} />
        {mapTab && canvas && lay && (
          <FullMap
            here={node}
            hereCanvas={canvas}
            hereLayout={lay}
            space={space}
            tab={mapTab}
            onTab={setMap}
            onClose={() => setMap(null)}
            onGo={(id) => {
              setMap(null)
              if (id !== node) goTo(id)
            }}
            onPlace={(s, n) => {
              setMap(null)
              const r = s === -1 ? lay.landing : s !== null ? lay.sections.get(s)?.rect : n !== null ? lay.nodes.get(n) : undefined
              if (r) window.setTimeout(() => flyTo(r, s ?? -1), 0)
            }}
          />
        )}
      </main>
    </div>
  )
}
