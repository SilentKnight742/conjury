/**
 * The full map (⤢ or M): an inset panel 56 px in from every edge, over the
 * dimmed canvas. Canvas tab: the silhouette, large, with section headings
 * and alerts only; click a place to go there. Map tab: the layer above,
 * this layer and the layers below, laid out automatically (nobody moves
 * nodes by hand); click a node or a crumb to change level. Esc or a click
 * outside goes back; "Go to canvas" opens the canvas of the level shown.
 */
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { api } from '../api/client'
import type { LayerCanvas, TreeNode } from '../api/types'
import { MapGraph } from '../blocks/MapCards'
import type { Layout } from '../canvas/layout'
import { estimatedLayout } from './estimate'
import { SafeText } from '../ui/SafeText'
import { Silhouette } from './Minimap'

export type MapTab = 'canvas' | 'map'

const isFile = (kind?: string) => !!kind && kind.endsWith('.file')

export function FullMap({
  here,
  hereCanvas,
  hereLayout,
  space,
  tab,
  onTab,
  onClose,
  onGo,
  onPlace,
}: {
  here: number
  hereCanvas: LayerCanvas
  hereLayout: Layout
  space: number
  tab: MapTab
  onTab: (t: MapTab) => void
  onClose: () => void
  /** Open the canvas of a level. */
  onGo: (node: number) => void
  /** Go to a place on this canvas (a section, the landing card, a node card). */
  onPlace: (section: number | null, node: number | null) => void
}) {
  const [level, setLevel] = useState(here)
  const layer = useQuery({ queryKey: ['layer', level], queryFn: () => api.layer(level) })
  const parent = layer.data?.trail.length && layer.data.trail.length > 1 ? layer.data.trail[layer.data.trail.length - 2].id : null
  const above = useQuery({ queryKey: ['layer', parent], queryFn: () => api.layer(parent!), enabled: parent !== null })
  const levelCanvas = useQuery({
    queryKey: ['layer-canvas', level],
    queryFn: () => api.layerCanvas(level),
    enabled: level !== here && tab === 'canvas',
  })
  const tree = useQuery({ queryKey: ['tree', space], queryFn: () => api.request<TreeNode>('GET', `/api/nodes/${space}/tree`) })
  const canvasData = level === here ? hereCanvas : levelCanvas.data
  const canvasLayout = useMemo(
    () => (level === here ? hereLayout : levelCanvas.data ? estimatedLayout(levelCanvas.data, 220) : null),
    [level, here, hereLayout, levelCanvas.data],
  )
  const trail = layer.data?.trail ?? []
  const b = canvasLayout?.bounds
  const view = b ? `${b.x - b.w * 0.04} ${b.y - b.h * 0.06} ${b.w * 1.08} ${b.h * 1.12}` : '0 0 1 1'
  const unit = b ? (b.w * 1.08) / 1900 : 1

  return (
    <div className="cj-fullmap-scrim" onPointerDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="cj-fullmap" role="dialog" aria-modal="true" aria-label="Full map">
        <header className="cj-fullmap-head">
          <span className="cj-mapobj-title">MAP</span>
          <nav className="cj-crumbs" aria-label="Level">
            {trail.map((t, i) => (
              <span key={t.id}>
                {i > 0 && <span className="cj-crumb-sep">›</span>}
                {i === trail.length - 1 ? (
                  <strong><SafeText text={t.title} /></strong>
                ) : (
                  <button type="button" onClick={() => setLevel(t.id)}>
                    <SafeText text={t.title} />
                  </button>
                )}
              </span>
            ))}
          </nav>
          <button type="button" className="cj-up" aria-label="Up one level" disabled={parent === null} onClick={() => parent !== null && setLevel(parent)}>
            ↰
          </button>
          <div className="cj-tabs" role="tablist">
            <button type="button" role="tab" aria-selected={tab === 'canvas'} onClick={() => onTab('canvas')}>
              Canvas
            </button>
            <button type="button" role="tab" aria-selected={tab === 'map'} onClick={() => onTab('map')}>
              Map
            </button>
          </div>
          <span className="cj-fullmap-hint">{tab === 'map' ? 'click a node to open its level' : 'click a place to go there'} · Esc to go back</span>
          <button type="button" className="cj-btn" onClick={() => onGo(level)}>
            Go to canvas
          </button>
        </header>
        <div className="cj-fullmap-body">
          {tab === 'canvas' ? (
            canvasData && canvasLayout ? (
              <svg className="cj-fullmap-sil" viewBox={view} preserveAspectRatio="xMidYMid meet" role="img" aria-label="This canvas from above">
                <Silhouette
                  layout={canvasLayout}
                  sections={canvasData.sections.filter((s) => !s.temporary)}
                  nodes={canvasData.nodes.filter((n) => n.placed)}
                  unit={unit}
                  headings
                  onPick={(s, n) => (level === here ? onPlace(s, n) : n !== null ? setLevel(n) : onGo(level))}
                />
              </svg>
            ) : null
          ) : (
            layer.data && (
              <div className="cj-maptab">
                {above.data && (
                  <div className="cj-above">
                    <div className="cj-caps">
                      Above · <SafeText text={above.data.node.title} /> · <SafeText text={layer.data.node.title} /> is one of its {above.data.children.length}{' '}
                      {above.data.node.inside.label ?? 'parts'}
                    </div>
                    <div className="cj-above-row">
                      {above.data.children.map((c) => (
                        <button key={c.id} type="button" className={`cj-chip${c.id === level ? ' is-current' : ''}`} onClick={() => setLevel(c.id)}>
                          {c.signal && c.signal !== 'needs_you' && <span className={`cj-glyph is-${{ act_now: 'fail', watch: 'watch', changed: 'changed' }[c.signal]}`} aria-hidden="true" />}
                          <SafeText text={c.title} />
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                <div className="cj-here-row">
                  <Stubs side="in" stubs={layer.data.stubs} />
                  <div className="cj-here">
                    <div className="cj-here-label">
                      <span className="cj-caps">Here</span> <strong><SafeText text={layer.data.node.title} /></strong>{' '}
                      <span className="cj-meta-left">
                        {layer.data.children.length} {layer.data.node.inside.label ?? 'parts'}
                        {level === here ? ' · you’re on this canvas' : ''}
                      </span>
                    </div>
                    {layer.data.children.length ? (
                      <MapGraph cards={layer.data.children} edges={layer.data.edges} onOpen={(id) => setLevel(id)} />
                    ) : (
                      <p className="cj-meta-left">Nothing inside this one.</p>
                    )}
                  </div>
                  <Stubs side="out" stubs={layer.data.stubs} />
                </div>
                {layer.data.children.some((c) => c.contents?.length) && (
                  <div className="cj-below">
                    <div className="cj-caps">Below · inside each part</div>
                    <div className="cj-below-row">
                      {layer.data.children.map((c) => (
                        <div key={c.id} className="cj-below-col">
                          {(c.contents ?? []).map((f) => (
                            <span key={f} className="cj-filechip mono">
                              <SafeText text={f} />
                            </span>
                          ))}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )
          )}
          {tree.data && <Navigator tree={tree.data} here={here} level={level} onLevel={setLevel} />}
        </div>
      </div>
    </div>
  )
}

function Stubs({ side, stubs }: { side: 'in' | 'out'; stubs: { side: string; title: string | null; label: string | null }[] }) {
  const mine = stubs.filter((s) => s.side === side).slice(0, 3)
  if (!mine.length) return <div className="cj-stubs" />
  return (
    <div className="cj-stubs">
      {mine.map((s, i) => (
        <div key={i} className="cj-stub">
          <div className="cj-caps">{side === 'in' ? 'Calls in' : 'Beside · called'}</div>
          <SafeText text={s.title ?? ''} />
        </div>
      ))}
    </div>
  )
}

function Navigator({ tree, here, level, onLevel }: { tree: TreeNode; here: number; level: number; onLevel: (id: number) => void }) {
  const rows: { node: TreeNode; depth: number }[] = []
  const walk = (n: TreeNode, depth: number) => {
    if (isFile(n.kind)) return
    rows.push({ node: n, depth })
    for (const c of n.children ?? []) walk(c, depth + 1)
  }
  walk(tree, 0)
  return (
    <nav className="cj-navigator" aria-label="Navigator">
      <div className="cj-navigator-head">
        <strong>Navigator</strong>
        <span className="cj-meta">all layers</span>
      </div>
      <ul>
        {rows.slice(0, 14).map(({ node, depth }) => (
          <li key={node.id} style={{ paddingLeft: 12 + depth * 16 }}>
            <button type="button" className={node.id === level ? 'is-level' : undefined} onClick={() => onLevel(node.id)}>
              <SafeText text={node.title} />
            </button>
            {node.id === here && <span className="cj-here-tag">here</span>}
          </li>
        ))}
        {rows.length > 14 && <li className="cj-meta-left" style={{ paddingLeft: 12 }}>+ {rows.length - 14} more</li>}
      </ul>
    </nav>
  )
}
