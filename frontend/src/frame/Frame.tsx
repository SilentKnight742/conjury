/**
 * The one frame (rules.md section 1): header, the canvas of the layer you
 * are at (with its minimap and the full map), the rails and the dock.
 * Everything else is state on top of it: flyouts, temporary sections in
 * focus, the thread with its wings and the centre peek, the live line and
 * Follow. The canvas is laid out here from the API's stored intent and the
 * measured heights; the minimap and the full map read the same layout.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { api } from '../api/client'
import type { CanvasObject, CanvasSection, LayerCanvas, SpaceStatus, ThreadRef } from '../api/types'
import type { BlockContext } from '../blocks/blocks'
import { text } from '../blocks/fields'
import { blockFor } from '../blocks/registry'
import { arrivalCamera, centreOn, clampPan, contains, fitCamera, visibleWorld, zBounds, zoomAt, type Camera, type Viewport } from '../canvas/camera'
import { layout as computeLayout, layoutSection, snap, type Rect, type SectionLayout } from '../canvas/layout'
import { DeleteRequests, RefusedToast } from '../canvas/Overlays'
import { World } from '../canvas/World'
import { LiveLine, InfoCard, type FollowState } from '../chat/LiveLine'
import { Peek, type PeekItem } from '../chat/Peek'
import { Switcher, ThreadColumn, Wing } from '../chat/Thread'
import { useThreadFocus } from '../chat/threadFocus'
import { currentReply, wingsOf } from '../chat/wings'
import { agentAt as whereIsAgent } from '../live/agent'
import { useLive } from '../live/context'
import { Pacer } from '../live/pacer'
import { BUSY_MS } from '../live/pill'
import { FullMap, type MapTab } from '../map/FullMap'
import { Minimap } from '../map/Minimap'
import { Dock, Header, LeftRail, RightRail, type AgentState, type Attachable } from './Chrome'
import { Flyout } from './Flyout'
import { filtered } from './widgetList'
import { HereFlyout, type HereTool } from './HereFlyout'
import { isTypingTarget, keyAction } from './keys'
import { useFollowSwap, useGoTo } from './navigation'

const HEADER_H = 56
const RING_MS = 1800 + 240
/** A temporary section opens at the viewport's top-left plus this. */
const TEMP_AT = { x: 104, y: 96 }
const COUNTDOWN_S = 3
const WING_W = 300
const WING_GAP = 12

function viewport(): Viewport {
  return { w: window.innerWidth, h: Math.max(200, window.innerHeight - HEADER_H) }
}

function agentState(status: SpaceStatus, working: boolean): AgentState {
  // "Disconnected mid-work" (S2Lost) needs a task to be mid-way: G3.5b.
  if (status.agent.paused) return 'paused'
  if (!status.agent.connected) return 'none'
  return working ? 'working' : 'idle'
}

function summaryLine(c: LayerCanvas, repo: string | undefined, isRoot: boolean): string {
  const lasting = c.sections.filter((s) => !s.temporary)
  const objects = lasting.reduce((n, s) => n + s.objects.length, 0)
  const map = lasting.some((s) => s.objects.some((o) => o.block === 'map'))
  const sections = lasting.length - (map ? 1 : 0)
  const name = isRoot && repo ? repo.replace(/^https?:\/\/github\.com\//, '').replace(/\/$/, '') : c.node.title
  let line = `${name} · ${sections} ${sections === 1 ? 'section' : 'sections'}, ${objects} ${objects === 1 ? 'object' : 'objects'}`
  if (map) line += ', and the MAP'
  else if (c.nodes.length) line += `, ${c.nodes.length} ${c.nodes.length === 1 ? 'part' : 'parts'} to go into`
  return line
}

/** An object's name, for chips and the @ list. */
function nameOf(o: CanvasObject): string {
  return text(o.fields, 'name', 'title', 'question', 'handle', 'what', 'path') || o.block
}

type Open = { kind: 'widget'; id: number } | { kind: 'here'; tool: HereTool } | null

export function Frame({ space, node, status }: { space: number; node: number; status: SpaceStatus }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const live = useLive()
  const [params, setParams] = useSearchParams()
  const canvasQ = useQuery({ queryKey: ['layer-canvas', node], queryFn: () => api.layerCanvas(node) })
  const layerQ = useQuery({ queryKey: ['layer', node], queryFn: () => api.layer(node) })
  const railsQ = useQuery({ queryKey: ['rails', node], queryFn: () => api.rails(node) })
  const threadQ = useQuery({ queryKey: ['thread', space], queryFn: () => api.thread(space) })
  const [vp, setVp] = useState<Viewport>(viewport)
  const [heights, setHeights] = useState<Map<number, number>>(new Map())
  const [landing, setLanding] = useState<{ w: number; h: number } | null>(null)
  const [cam, setCam] = useState<Camera | null>(null)
  const [animate, setAnimate] = useState(false)
  const [ringed, setRinged] = useState<number | null>(null)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [open, setOpen] = useState<Open>(() => {
    const w = Number(params.get('widget'))
    return w ? { kind: 'widget', id: w } : null
  })
  const [filters, setFilters] = useState<Record<number, string | null>>({})
  const [overlaysOff, setOverlaysOff] = useState<Set<number>>(new Set())
  const [freshWidget, setFreshWidget] = useState<number | null>(null)
  const thread = useThreadFocus(params.get('thread') === '1')
  const { open: threadOpen, setOpen: setThreadOpen, selected: selectedMsg, select: setSelectedMsg } = thread
  const [switcher, setSwitcher] = useState(false)
  const [peek, setPeek] = useState<number | null>(() => (params.get('peek') ? Number(params.get('peek')) : null))
  const [hover, setHover] = useState<number | null>(null)
  // Related items opened from the peek's chips, on top of the peeked card.
  const [peekStack, setPeekStack] = useState<PeekItem[]>([])
  const [writing, setWriting] = useState(false)
  const [draft, setDraft] = useState('')
  const [attached, setAttached] = useState<number[]>([])
  const [follow, setFollow] = useState<FollowState>(() => (params.get('follow') === '1' ? 'on' : 'off'))
  const [countdown, setCountdown] = useState<number | null>(null)
  // Where each temporary section opened (fixed once, where you were).
  const [tempAt, setTempAt] = useState<Map<number, { x: number; y: number }>>(new Map())
  const [closedTemps, setClosedTemps] = useState<Set<number>>(new Set())
  // Pacing: objects the agent adds are revealed 80 ms apart (motion.md).
  const [hidden, setHidden] = useState<Set<number>>(new Set())
  const [arriving, setArriving] = useState<Set<number>>(new Set())
  const known = useRef<Set<number> | null>(null)
  const pacer = useRef<Pacer | null>(null)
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

  // New objects since the last data: queue them; the first load shows all.
  useEffect(() => {
    if (!canvas) return
    const ids = canvas.sections.flatMap((s) => s.objects.map((o) => o.id))
    if (known.current === null) {
      known.current = new Set(ids)
      return
    }
    const fresh = ids.filter((id) => !known.current!.has(id)).sort((a, b) => a - b)
    if (!fresh.length) return
    fresh.forEach((id) => known.current!.add(id))
    pacer.current ??= new Pacer((shown, jump) => {
      setHidden((h) => new Set([...h].filter((id) => !shown.includes(id))))
      if (!jump) {
        setArriving((a) => new Set([...a, ...shown]))
        window.setTimeout(() => setArriving((a) => new Set([...a].filter((id) => !shown.includes(id)))), 700)
      }
    })
    setHidden((h) => new Set([...h, ...fresh]))
    pacer.current.push(fresh)
  }, [canvas])
  useEffect(() => () => pacer.current?.flush(true), [])

  const isRoot = node === space
  const gap = canvas?.node.kind === 'code.repo' || isRoot ? 200 : 220
  // Overlays follow each flyout's filter, and its switch turns them off.
  const tagOk = useMemo(() => {
    const allowed = new Map<number, Set<number> | null>()
    for (const w of railsQ.data?.right ?? []) {
      if (overlaysOff.has(w.id)) allowed.set(w.id, new Set())
      else if (filters[w.id]) allowed.set(w.id, new Set(filtered(w, filters[w.id] ?? null).map((r) => r.id)))
      else allowed.set(w.id, null)
    }
    return (t: { widget: number; record: number }) => {
      const a = allowed.get(t.widget)
      return a === undefined || a === null || a.has(t.record)
    }
  }, [railsQ.data, overlaysOff, filters])
  const sections: CanvasSection[] = useMemo(
    () =>
      (canvas?.sections ?? [])
        .filter((s) => !s.temporary)
        .map((s) => ({
          ...s,
          objects: s.objects.filter((o) => !hidden.has(o.id)).map((o) => (o.tags.length ? { ...o, tags: o.tags.filter(tagOk) } : o)),
        })),
    [canvas, hidden, tagOk],
  )
  const temporary = useMemo(
    () => (canvas?.sections ?? []).filter((s) => s.temporary && !closedTemps.has(s.id)),
    [canvas, closedTemps],
  )
  const nodeCards = useMemo(
    () =>
      (canvas?.nodes ?? [])
        .filter((n) => n.placed)
        .map((n) => ({ ...n, badges: n.badges.filter((b) => b.widget === undefined || !overlaysOff.has(b.widget)) })),
    [canvas, overlaysOff],
  )
  // A widget built in the chat pops onto the rail with a "New widget" bubble.
  const knownWidgets = useRef<Set<number> | null>(null)
  useEffect(() => {
    const ids = (railsQ.data?.right ?? []).map((w) => w.id)
    if (!railsQ.data) return
    if (knownWidgets.current === null) {
      knownWidgets.current = new Set(ids)
      return
    }
    const added = ids.filter((id) => !knownWidgets.current!.has(id))
    ids.forEach((id) => knownWidgets.current!.add(id))
    if (!added.length) return
    setFreshWidget(added[added.length - 1])
    const t = window.setTimeout(() => setFreshWidget(null), 6000)
    return () => window.clearTimeout(t)
  }, [railsQ.data])
  const heightOf = useCallback(
    (o: CanvasObject) => heights.get(o.id) ?? blockFor(o.block).estimate(o),
    [heights],
  )
  const lay = useMemo(() => {
    if (!canvas) return null
    const h = new Map<number, number>()
    for (const s of sections) for (const o of s.objects) h.set(o.id, heightOf(o))
    return computeLayout({
      landing: landing ?? { w: 560, h: 480 },
      sections: sections.map((s) => ({ ...s, objects: s.objects.map((o) => o.id) })),
      nodes: nodeCards,
      heights: h,
      fallback: 90,
      gap,
    })
  }, [canvas, sections, nodeCards, heightOf, landing, gap])
  const zRange = useMemo<[number, number]>(() => (lay ? zBounds(lay.bounds, vp) : [0.1, 1.6]), [lay, vp])

  // Where you arrive: the landing card (or ?cam=far / mid for a fixed view),
  // until the first input moves the camera.
  const arrival = useMemo<Camera | null>(() => {
    if (!lay || !landing) return null
    const how = params.get('cam')
    if (how === 'far') return fitCamera(lay.bounds, vp)
    if (how === 'mid') return centreOn(lay.landing, vp, Math.max(zRange[0], 0.5))
    // An empty layer: the landing card alone, centred (clear of the minimap).
    const only = lay.bounds.w <= lay.landing.w + 1
    if (only) return centreOn(lay.landing, vp, Math.max(zRange[0], Math.min(1, (vp.h - 140) / lay.landing.h)))
    return arrivalCamera(lay.landing, vp, zRange[0])
  }, [lay, landing, vp, zRange, params])
  const camNow = cam ?? arrival

  // Temporary sections open where you are: the viewport's top-left + 104 x 96.
  // (Set while rendering, once per new section: where you were when it came.)
  const unplacedTemps = camNow ? temporary.filter((s) => !tempAt.has(s.id)) : []
  if (unplacedTemps.length && camNow) {
    const at = { x: snap((TEMP_AT.x - camNow.x) / camNow.z), y: snap((TEMP_AT.y - camNow.y) / camNow.z) }
    setTempAt(new Map([...tempAt, ...unplacedTemps.map((t) => [t.id, at] as const)]))
  }
  const temps = useMemo(() => {
    const widgets = new Map((railsQ.data?.right ?? []).map((w) => [w.id, w.title]))
    return temporary.flatMap((s) => {
      const at = tempAt.get(s.id)
      if (!at) return []
      const h = new Map(s.objects.map((o) => [o.id, heightOf(o)]))
      const l = layoutSection({ ...s, objects: s.objects.map((o) => o.id) }, h, 90)
      const layout: SectionLayout = { rect: { x: at.x, y: at.y, w: l.width, h: l.height }, objects: l.objects, contentH: l.contentH, folded: [], objectW: l.objectW }
      return [{ section: s, layout, widget: s.widget !== null ? (widgets.get(s.widget) ?? null) : null }]
    })
  }, [temporary, tempAt, heightOf, railsQ.data])

  const ring = useCallback((id: number) => {
    setRinged(id)
    window.setTimeout(() => setRinged((r) => (r === id ? null : r)), RING_MS)
  }, [])
  /** An asked-for camera move: animated, unless the target is in view. */
  const flyTo = useCallback(
    (r: Rect, ringId: number, room = 0) => {
      if (!camNow) return
      const seen = visibleWorld({ ...camNow, x: camNow.x }, { w: vp.w - room, h: vp.h })
      if (!contains(seen, r)) {
        const z = Math.max(zRange[0], Math.min(camNow.z, (vp.w - room - 200) / r.w, (vp.h - 160) / r.h, 1))
        const c = centreOn(r, { w: vp.w - room, h: vp.h }, z)
        setAnimate(true)
        setCam(c)
      }
      ring(ringId)
    },
    [camNow, vp, zRange, ring],
  )
  const objectRect = useCallback(
    (id: number): Rect | null => {
      if (!lay) return null
      for (const [, sl] of lay.sections) {
        const r = sl.objects.get(id)
        if (r) return { x: sl.rect.x + r.x, y: sl.rect.y + r.y, w: r.w, h: r.h }
      }
      return null
    },
    [lay],
  )

  const clearSelected = useCallback(() => setSelected(new Set()), [])
  const goTo = useGoTo(space, clearSelected)
  const trail = useMemo(() => layerQ.data?.trail ?? [], [layerQ.data])
  const up = useCallback(() => {
    if (trail.length > 1) goTo(trail[trail.length - 2].id)
  }, [trail, goTo])

  // ---------- the agent: the live line, Follow, the minimap blip ----------
  const events = useMemo(() => live.activity.flatMap((a) => (a.kind === 'event' ? [a.event] : [])), [live.activity])
  const [now, setNow] = useState(() => status.now)
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(t)
  }, [])
  const agent = useMemo(() => (status.agent.connected ? whereIsAgent(events, now, BUSY_MS) : null), [events, now, status.agent.connected])
  const agentHere = agent && agent.canvas === node
  const agentWhere = agent?.canvas === node ? (canvas?.node.title ?? '') : agent?.canvas ? (titleOf(agent.canvas, layerQ.data, trail) ?? 'another layer') : ''
  const agentObj = agentHere && agent?.placement && !hidden.has(agent.placement) ? agent.placement : null

  // Follow, holding: the camera moves to each lasting change here.
  const lastFollowed = useRef<number | null>(null)
  useEffect(() => {
    if (follow !== 'on' || !agentObj || lastFollowed.current === agentObj) return
    const r = objectRect(agentObj)
    if (!r) return
    lastFollowed.current = agentObj
    // Follow subscribes the camera to where the agent acts: moving it here
    // is the point of the effect.
    // oxlint-disable-next-line react/set-state-in-effect
    flyTo(r, agentObj)
  }, [follow, agentObj, objectRect, flyTo])
  // Following to another canvas: a 3 s countdown, then the swap.
  const away = follow === 'on' && agent && agent.canvas !== null && agent.canvas !== node ? agent.canvas : null
  useFollowSwap(away, goTo, COUNTDOWN_S, setCountdown)
  const shownCountdown = away === null ? null : (countdown ?? COUNTDOWN_S)

  const input = useCallback(() => {
    setAnimate(false)
    setCam((c) => c ?? arrival)
    setFollow((f) => (f === 'on' ? 'paused' : f))
  }, [arrival])

  // ---------- keys ----------
  const closeTop = (): boolean => {
    if (peekStack.length) return setPeekStack((st) => st.slice(0, -1)), true
    if (peek !== null) return setPeek(null), true
    if (threadOpen) return setThreadOpen(false), true
    if (temporary.length) {
      const last = temporary[temporary.length - 1]
      setClosedTemps((c) => new Set([...c, last.id]))
      void api.closeSection(last.id).then(() => qc.invalidateQueries({ queryKey: ['layer-canvas', node] }))
      return true
    }
    if (open) return setOpen(null), true
    return false
  }
  const closeTopRef = useRef(closeTop)
  useEffect(() => {
    closeTopRef.current = closeTop
  })
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const typing = isTypingTarget(e.target)
      if (e.key === 'Escape' && !mapTab && !typing && closeTopRef.current()) {
        e.preventDefault()
        return
      }
      const a = keyAction(e, { typing, mapOpen: mapTab !== null, selection: selected.size > 0 })
      if (!a) return
      e.preventDefault()
      setFollow((f) => (f === 'on' ? 'paused' : f))
      if (a === 'up') up()
      else if (a === 'map') setMap(mapTab ? null : 'map')
      else if (a === 'close-map') setMap(null)
      else if (a === 'clear') setSelected(new Set())
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [mapTab, selected, up, setMap])

  // ---------- writes ----------
  const refresh = () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === node || q.queryKey[1] === space })
  const patchSection = (id: number, patch: Partial<CanvasSection>) =>
    qc.setQueryData<LayerCanvas>(['layer-canvas', node], (c) =>
      c ? { ...c, sections: c.sections.map((s) => (s.id === id ? { ...s, ...patch } : s)) } : c,
    )
  const moveSection = useMutation({
    mutationFn: ({ id, change }: { id: number; change: Parameters<typeof api.moveSection>[1] }) => api.moveSection(id, change),
    onSettled: () => qc.invalidateQueries({ queryKey: ['layer-canvas', node] }),
  })
  const allObjects = useMemo(() => (canvas?.sections ?? []).flatMap((s) => s.objects), [canvas])
  const attachedChips: Attachable[] = attached.flatMap((id) => {
    const o = allObjects.find((x) => x.id === id)
    return o ? [{ id, name: nameOf(o) }] : []
  })
  const send = async (t: string, refs: number[]) => {
    await api.sendRefs(node, t, refs)
    setAttached([])
    thread.sent()
    void qc.invalidateQueries({ queryKey: ['thread', space] })
  }

  const ctx: BlockContext = useMemo(
    () => ({ now: canvas?.now ?? 0, onEnter: (id: number) => goTo(id), onFullMap: () => setMap('map') }),
    [canvas?.now, goTo, setMap],
  )

  // ---------- the thread: wings and the peek ----------
  const messages = useMemo(() => threadQ.data?.messages ?? [], [threadQ.data])
  const current = useMemo(() => currentReply(messages, selectedMsg), [messages, selectedMsg])
  const wings = useMemo(() => wingsOf(current), [current])
  const allRefs = useMemo(() => [...wings.left, ...wings.right], [wings])
  const peeked = peek !== null ? (allRefs.find((r) => r.n === peek) ?? null) : null
  const peekSide: 'left' | 'right' | null = peeked ? (wings.left.includes(peeked) ? 'left' : 'right') : null
  const peekItem: PeekItem | null = peeked
    ? (peekStack[peekStack.length - 1] ?? { object: peeked.object, canvas: peeked.canvas, section: peeked.section, n: peeked.n, related: peeked.related })
    : null
  const fromOf = useCallback(
    (r: ThreadRef) => {
      const rect = r.canvas.id === node ? objectRect(r.object.id) : null
      if (rect && camNow) return { x: (rect.x + rect.w / 2) * camNow.z + camNow.x, y: (rect.y + rect.h / 2) * camNow.z + camNow.y + HEADER_H }
      return { x: vp.w / 2, y: HEADER_H }
    },
    [node, objectRect, camNow, vp.w],
  )
  const slotOf = (side: 'left' | 'right') => (i: number) => ({
    x: side === 'left' ? 72 + WING_W / 2 : vp.w - 72 - WING_W / 2,
    y: HEADER_H + 80 + i * (150 + WING_GAP),
  })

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
  const connected = status.agent.connected
  const narrow = vp.w < 1360
  const widget = open?.kind === 'widget' ? (railsQ.data?.right.find((w) => w.id === open.id) ?? null) : null
  const blipRect = agentObj ? objectRect(agentObj) : null

  return (
    <div className={`cj-frame${mapTab ? ' has-map' : ''}${threadOpen ? ' has-thread' : ''}${peeked ? ' has-peek' : ''}`}>
      <Header
        trail={trail}
        summary={canvas ? summaryLine(canvas, status.brief.repo, isRoot) : ''}
        agent={agentState(status, !!agent)}
        onTrail={(id) => goTo(id)}
        onUp={up}
        connectTo={`/spaces/${space}/connect`}
      />
      <main className="cj-stage">
        {canvas && lay && (
          <World
            canvas={canvas}
            sections={sections}
            nodes={nodeCards}
            layout={lay}
            cam={camNow ?? { x: -99999, y: 0, z: 1 }}
            animate={animate}
            vp={vp}
            zRange={zRange}
            scrollZooms={scrollZooms}
            connected={connected}
            ringed={ringed}
            selected={selected}
            attached={new Set(attached)}
            arriving={arriving}
            temps={temps}
            agentAt={agentObj}
            ctx={ctx}
            onCamera={setCam}
            onSelect={setSelected}
            onHeights={setHeights}
            onLanding={setLanding}
            onObject={(id) => {
              if (writing || attached.length) setAttached((a) => (a.includes(id) ? a.filter((x) => x !== id) : [...a, id].slice(-12)))
            }}
            onKeepTemp={(id) => void api.keepSection(id).then(refresh)}
            onCloseTemp={(id) => {
              setClosedTemps((c) => new Set([...c, id]))
              void api.closeSection(id).then(refresh)
            }}
            onIndex={(id) => {
              const r = lay.sections.get(id)?.rect
              if (r) flyTo(r, id)
            }}
            onCta={(kind) => {
              if (kind === 'read') void send(`Read ${canvas.node.title}`, [])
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
        <LeftRail open={open?.kind === 'here' ? open.tool : null} onOpen={(t) => setOpen(open?.kind === 'here' && open.tool === t ? null : { kind: 'here', tool: t as HereTool })} />
        <RightRail
          rails={railsQ.data}
          open={open?.kind === 'widget' ? open.id : null}
          fresh={freshWidget}
          onOpen={(id) => {
            setFreshWidget((f) => (f === id ? null : f))
            setOpen(open?.kind === 'widget' && open.id === id ? null : { kind: 'widget', id })
          }}
          onAsk={() => {
            setDraft('Make me a widget that ')
            window.dispatchEvent(new KeyboardEvent('keydown', { key: '/' }))
          }}
        />
        {widget && (
          <Flyout
            widget={widget}
            filter={filters[widget.id] ?? null}
            overlays={!overlaysOff.has(widget.id)}
            onFilter={(v) => setFilters((f) => ({ ...f, [widget.id]: v }))}
            onOverlays={(on) => setOverlaysOff((s) => (on ? new Set([...s].filter((x) => x !== widget.id)) : new Set([...s, widget.id])))}
            onClose={() => setOpen(null)}
            onPlace={(value) => {
              const title = value ? `${value.charAt(0).toUpperCase()}${value.slice(1)}s` : null
              void api.placeWidget(widget.id, node, title, value).then(refresh)
            }}
            onJump={() => {
              if (!widget.placed) return
              if (widget.placed.canvas !== node) return goTo(widget.placed.canvas, { widget: String(widget.id) })
              const r = lay?.sections.get(widget.placed.section)?.rect
              if (r) flyTo(r, widget.placed.section, 376 + 64 + 24)
            }}
            onRemove={() => {
              setOpen(null)
              void api.removeWidget(widget.id).then(refresh)
            }}
            onChange={() => {
              setDraft(`Change the ${widget.title} widget: `)
              window.dispatchEvent(new KeyboardEvent('keydown', { key: '/' }))
            }}
            onAsk={(t) => {
              setDraft(t)
              window.dispatchEvent(new KeyboardEvent('keydown', { key: '/' }))
            }}
          />
        )}
        {open?.kind === 'here' && canvas && (
          <HereFlyout
            tool={open.tool}
            space={space}
            canvas={canvas}
            onClose={() => setOpen(null)}
            onSection={(id) => {
              const r = lay?.sections.get(id)?.rect
              if (r) flyTo(r, id)
            }}
            onObject={(id) => {
              const r = objectRect(id)
              if (r) flyTo(r, id)
            }}
            onNode={(id) => goTo(id)}
          />
        )}
        {canvas && lay && camNow && (
          <Minimap
            layout={lay}
            sections={sections}
            nodes={nodeCards}
            cam={camNow}
            vp={vp}
            narrow={narrow}
            scrollZooms={scrollZooms}
            blip={blipRect}
            onScrollZooms={(on) => {
              setScrollZooms(on)
              try {
                localStorage.setItem('conjury.scrollZooms', on ? '1' : '0')
              } catch {
                // private window: it just isn't remembered
              }
            }}
            onPan={(x, y) => {
              input()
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
        {threadOpen && (
          <>
            <div className="cj-defocus" aria-hidden="true" onPointerDown={() => (peek !== null ? setPeek(null) : setThreadOpen(false))} />
            {!peeked && (
              <>
                <Wing side="left" refs={wings.left} here={node} hover={hover} peek={peek} ctx={ctx} from={fromOf} slot={slotOf('left')} onHover={setHover} onPeek={(n) => (setPeekStack([]), setPeek(n))} />
                <Wing side="right" refs={wings.right} more={wings.more} here={node} hover={hover} peek={peek} ctx={ctx} from={fromOf} slot={slotOf('right')} onHover={setHover} onPeek={(n) => (setPeekStack([]), setPeek(n))} />
              </>
            )}
            {peeked && peekItem && (
              <Peek
                item={peekItem}
                canBack={peekStack.length > 0}
                here={node}
                ctx={ctx}
                side={peekSide ?? 'right'}
                onBack={() => setPeekStack((st) => st.slice(0, -1))}
                onOpen={(r) => setPeekStack((st) => [...st, { object: r.object, canvas: r.canvas, section: null, n: null, related: [] }])}
                onClose={() => {
                  setPeekStack([])
                  setPeek(null)
                }}
                onAsk={() => {
                  if (peekItem.object.id > 0) setAttached((a) => [...new Set([...a, peekItem.object.id])])
                  window.dispatchEvent(new KeyboardEvent('keydown', { key: '/' }))
                }}
                onShow={() => {
                  const target = peekItem
                  setPeekStack([])
                  setPeek(null)
                  setThreadOpen(false)
                  if (!target.canvas) return
                  if (target.canvas.id !== node) return goTo(target.canvas.id)
                  const r = objectRect(target.object.id)
                  if (r) window.setTimeout(() => flyTo(r, target.object.id), 0)
                }}
              />
            )}
          </>
        )}
        <div className={`cj-chatunit${peeked ? ` is-docked is-${peekSide === 'left' ? 'right' : 'left'}` : ''}`}>
          {threadOpen && (
            <ThreadColumn
              space={space}
              messages={messages}
              hover={hover}
              onHover={setHover}
              current={current?.id ?? null}
              onSelect={(id) => {
                setPeek(null)
                setPeekStack([])
                setSelectedMsg(id)
              }}
              onOpenWidget={(id) => {
                setThreadOpen(false)
                setOpen({ kind: 'widget', id })
              }}
              onChangeWidget={(title) => setDraft(`Change the ${title} widget: `)}
            />
          )}
          {!threadOpen && !connected && canvas && status.agent.paused && (
            <InfoCard
              title="Claude Code paused"
              text={`no activity for about ten minutes; run ${status.agent.resume ?? '/mcp__conjury__map'} in Claude Code to resume`}
              to={`/spaces/${space}/connect`}
              action="Reconnect"
            />
          )}
          {!threadOpen && !connected && canvas && !status.agent.paused && <InfoCard title="No agent connected" text="everything still reads; asking is off until Claude Code is connected" to={`/spaces/${space}/connect`} />}
          {!threadOpen && connected && agent && (
            <LiveLine
              doing={agent.doing}
              where={agentWhere}
              elsewhere={!agentHere}
              follow={follow}
              countdown={shownCountdown}
              onWhere={() => agent.canvas !== null && agent.canvas !== node && goTo(agent.canvas)}
              onFollow={(on) => {
                lastFollowed.current = null
                setFollow(on ? 'on' : 'off')
              }}
              onCancel={() => setFollow('paused')}
            />
          )}
          <Dock
            layer={canvas?.node.title ?? ''}
            connected={connected}
            offline={status.agent.paused ? `Paused · run ${status.agent.resume ?? '/mcp__conjury__map'} to resume` : undefined}
            docked={null}
            attached={attachedChips}
            candidates={allObjects.map((o) => ({ id: o.id, name: nameOf(o) }))}
            threadOpen={threadOpen}
            switcher={switcher ? <Switcher onPick={() => (setSwitcher(false), setThreadOpen(true))} /> : null}
            draft={draft}
            onDraft={setDraft}
            onSend={send}
            onThread={() => {
              setSwitcher(false)
              setThreadOpen((t) => !t)
              setPeek(null)
            }}
            onSwitcher={() => setSwitcher((s) => !s)}
            onFocus={(f) => {
              // Leaving the box to click an object still counts as writing.
              if (f) {
                setWriting(true)
                setFollow((x) => (x === 'on' ? 'paused' : x))
              } else window.setTimeout(() => setWriting(false), 400)
            }}
            onAttach={(id) => setAttached((a) => [...new Set([...a, id])])}
            onDetach={(id) => setAttached((a) => a.filter((x) => x !== id))}
          />
        </div>
        <div className="cj-overlays">
          <DeleteRequests space={space} />
          <div className="toasts">
            <RefusedToast space={space} connected={connected} />
          </div>
        </div>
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

function titleOf(id: number, layer: { children: { id: number; title: string }[] } | undefined, trail: { id: number; title: string }[]): string | null {
  return layer?.children.find((c) => c.id === id)?.title ?? trail.find((t) => t.id === id)?.title ?? null
}

