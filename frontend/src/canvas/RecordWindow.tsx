/**
 * A record window floating over the node: type tag, path or number, where it
 * lives, its attention, a code excerpt (the line in question highlighted),
 * every cell with its provenance and mark, its links and its history.
 * Missing values are said plainly, never guessed.
 */
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { Cell, Shape } from '../api/types'
import { actorName, asText, clock, fromLine, shortSource, sortSignals, summarise } from '../lib/format'
import { FloatingWindow } from '../shell/FloatingWindow'
import { MarkTag } from '../ui/bits'
import { SafeText } from '../ui/SafeText'
import { SignalStrip } from '../widgets/WidgetView'

const human = (slot: string) => slot.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())

export function CodeExcerpt({ code, start, hot }: { code: string; start: number; hot: number | null }) {
  const lines = code.split('\n')
  return (
    <pre className="excerpt" aria-label="Code excerpt">
      {lines.map((l, i) => {
        const n = start + i
        return (
          <span key={i} className={`code-line${n === hot ? ' is-hot' : ''}`}>
            <span className="ln">{n}</span>
            {l || ' '}
            {'\n'}
          </span>
        )
      })}
    </pre>
  )
}

export function RecordWindow({ id, nodeTitle, onClose }: { id: number; nodeTitle: string; onClose: () => void }) {
  const hist = useQuery({ queryKey: ['record', 0, id], queryFn: () => api.history(id) })
  const shapes = useQuery({ queryKey: ['shapes'], queryFn: api.shapes, staleTime: Infinity })
  const r = hist.data?.record
  const shape: Shape | undefined = shapes.data?.find((s) => s.key === r?.shape)
  const label = shape?.label?.one ?? r?.shape.split('.')[1]?.replace(/_/g, ' ') ?? 'record'
  const get = (slot: string) => r?.cells.find((c) => c.slot === slot)
  const code = r?.cells.find((c) => c.kind === 'code' && c.value)
  const heading = asText(get('path')?.value ?? (get('number') ? `#${asText(get('number')?.value)}` : get('title')?.value))
  const shown = new Set(['path', 'excerpt', 'excerpt_start', 'hot_line', 'url'])
  const url = asText(get('url')?.value)
  return (
    <FloatingWindow
      storeKey={`conjury.win.record`}
      title={`${label.toUpperCase()}`}
      meta={<span className="mono window-meta">{heading}</span>}
      width={620}
      height={720}
      at={{ right: 40, top: 80 }}
      reveal={id}
      onClose={onClose}
    >
      {hist.isLoading && <p className="faint pad">Loading…</p>}
      {hist.error && <p className="error-line pad" role="alert">{describeError(hist.error)}</p>}
      {r && (
        <div className="record">
          <p className="faint">
            in {nodeTitle}
            {r.created && ` · ${actorName(r.created.actor)} · ${clock(r.created.time)}`}
          </p>
          {sortSignals(r.signals ?? []).map((s) => (
            <SignalStrip key={s.rule} signal={s} />
          ))}
          {code && (
            <CodeExcerpt
              code={asText(code.value)}
              start={Number(get('excerpt_start')?.value ?? 1)}
              hot={get('hot_line')?.value ? Number(get('hot_line')?.value) : null}
            />
          )}
          <dl className="cells">
            {r.cells
              .filter((c) => !shown.has(c.slot) && c.kind !== 'code')
              .map((c: Cell) => {
                const by = r.set_by?.[c.slot]
                const missing = c.value === null || c.value === ''
                return (
                  <div key={c.slot} className="cell-row">
                    <dt>{human(c.slot)}</dt>
                    <dd>
                      {missing ? (
                        <span className="missing">— missing</span>
                      ) : (
                        <span className="cell-value">
                          <SafeText text={c.kind === 'boolean' ? (c.value ? 'yes' : 'no') : c.value} />
                        </span>
                      )}
                      {!missing && (
                        <span className="cell-prov">
                          {[by && `${actorName(by.actor)} · ${clock(by.time)}`, c.source && c.source !== 'self' ? `from ${shortSource(c.source)}` : '']
                            .filter(Boolean)
                            .join(' · ')}
                        </span>
                      )}
                    </dd>
                    <MarkTag mark={missing ? null : c.mark} />
                  </div>
                )
              })}
          </dl>
          {r.links.length > 0 && (
            <section className="record-links">
              <h3>Links</h3>
              <ul>
                {r.links.map((l) => (
                  <li key={l.id}>
                    <span className="mono">{l.kind.split('.')[1]}</span> {l.from.type} {l.from.id} → {l.to.type} {l.to.id}
                    <MarkTag mark={l.mark} />
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section className="record-history">
            <h3>History</h3>
            <ul>
              {(hist.data?.events ?? []).map((e) => {
                const s = summarise(e, new Map())
                return (
                  <li key={e.id}>
                    <span className="mono faint">{clock(e.time, true)}</span> {actorName(e.actor)} · {s.verb} {s.target}
                    {fromLine(e.operations.map((o) => o.source)) && <span className="faint"> · {fromLine(e.operations.map((o) => o.source))}</span>}
                  </li>
                )
              })}
            </ul>
          </section>
          <footer className="record-foot">
            {url && (
              <a className="btn" href={url} target="_blank" rel="noopener noreferrer">
                Open on GitHub ↗
              </a>
            )}
            {get('path')?.value != null && (
              <button type="button" className="btn" onClick={() => void navigator.clipboard?.writeText(asText(get('path')?.value))}>
                Copy path
              </button>
            )}
            <span className="faint">
              {get('path') ? 'You edit in your editor. Conjury never changes the file.' : 'Conjury never writes to GitHub.'}
            </span>
          </footer>
        </div>
      )}
    </FloatingWindow>
  )
}
