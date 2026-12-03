/**
 * A widget: the kit's frame (header with title and kind tag, body, footer
 * with provenance and mark) around one of the views, filled from the
 * widget's records through its field map.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { RecordView, Signal, Widget } from '../api/types'
import {
  actorKind,
  actorName,
  asText,
  clock,
  field,
  fieldSlot,
  fromLine,
  sortSignals,
  strongestMark,
} from '../lib/format'
import { Glyph, KindTag, MarkTag } from '../ui/bits'
import { Lines, SafeText } from '../ui/SafeText'

export interface WidgetProps {
  widget: Widget
  space: number
  fresh: Set<number>
  ticked: Set<number>
  onOpenRecord: (id: number) => void
}

function provenance(widget: Widget): string {
  const records = widget.records
  if (!records.length) return ''
  const actors = [...new Set(records.map((r) => r.created?.actor).filter(Boolean) as string[])]
  const who = actors.length ? actors.map(actorName).join(' and ') : ''
  const sources = records.flatMap((r) => r.cells.map((c) => c.source))
  const latest = Math.max(...records.map((r) => r.created?.time ?? 0))
  const verb = { card: 'written', list: 'linked', map: 'mapped', checklist: 'set out', notes: 'notes', table: 'listed', metric: 'counted' }[widget.view]
  const parts = [who && (verb === 'notes' ? `by ${who}` : `${verb} by ${who}`), fromLine(sources), latest ? clock(latest) : '']
  return parts.filter(Boolean).join(' · ')
}

export function SignalStrip({ signal }: { signal: Signal }) {
  return (
    <div className={`strip strip-${signal.severity}`}>
      <Glyph severity={signal.severity} />
      <div className="strip-text">
        <span className="strip-label">
          <SafeText text={signal.label} />
        </span>
        {signal.quote && (
          <span className="strip-quote">
            “<SafeText text={signal.quote} />”
          </span>
        )}
        <span className="strip-src">
          {[signal.detail, fromLine(signal.sources)].filter(Boolean).join(' · ')}
          {signal.tainted && <> · <MarkTag mark="outside" /></>}
        </span>
      </div>
    </div>
  )
}

function Frame({
  widget,
  attention,
  extra,
  footer,
  children,
}: {
  widget: Widget
  attention: boolean
  extra?: ReactNode
  footer?: string
  children: ReactNode
}) {
  const mark = strongestMark(widget.records.flatMap((r) => r.cells))
  const prov = footer ?? provenance(widget)
  return (
    <section className={`widget${attention ? ' has-signal' : ''}`} aria-label={widget.title}>
      <header className="widget-head">
        <h3>{widget.title}</h3>
        {extra}
        <KindTag>{widget.view === 'map' ? 'MAP' : widget.view.toUpperCase()}</KindTag>
      </header>
      <div className="widget-body">{children}</div>
      {(prov || mark) && (
        <footer className="widget-foot">
          <span className="prov">{prov}</span>
          <MarkTag mark={mark === 'agent' ? null : mark} />
        </footer>
      )}
    </section>
  )
}

function Empty({ text }: { text: string }) {
  return <p className="widget-empty">{text}</p>
}

function CardView({ widget, onOpenRecord }: WidgetProps) {
  const r = widget.records[0]
  if (!r) return <Empty text="Nothing here yet." />
  const m = widget.config
  const meta = field(r, m, 'meta')
  const main = field(r, m, 'main')
  const badges = asText(field(r, m, 'badge'))
    .split(',')
    .map((b) => b.trim())
    .filter(Boolean)
  const body = field(r, m, 'body')
  const showMain = main !== null && fieldSlot(r, m, 'main') !== fieldSlot(r, m, 'body')
  return (
    <div className="card-view">
      {meta !== null && <div className="mono meta">{asText(meta)}</div>}
      {showMain && m.main && (
        <button type="button" className="card-title link-like" onClick={() => onOpenRecord(r.id)}>
          <SafeText text={main} />
        </button>
      )}
      {badges.length > 0 && (
        <div className="tags">
          {badges.map((b) => (
            <span key={b} className="tag">
              {b}
            </span>
          ))}
        </div>
      )}
      {body !== null && <Lines text={body} />}
      {sortSignals(r.signals ?? []).map((s) => (
        <SignalStrip key={s.rule + s.record} signal={s} />
      ))}
    </div>
  )
}

function stateTag(state: string) {
  if (!state) return null
  return <span className={`state-tag state-${state}`}>{state.toUpperCase()}</span>
}

function ListView({ widget, onOpenRecord }: WidgetProps) {
  const m = widget.config
  if (!widget.records.length) return <Empty text="Nothing listed yet." />
  return (
    <ul className="rows">
      {widget.records.map((r) => {
        const meta = field(r, m, 'meta')
        const isPr = r.shape.endsWith('pull_request')
        const top = sortSignals(r.signals ?? [])[0]
        return (
          <li key={r.id}>
            <button type="button" className="row" onClick={() => onOpenRecord(r.id)}>
              {stateTag(asText(field(r, m, 'badge')))}
              <span className="row-text">
                <span className="row-main">
                  {top && <Glyph severity={top.severity} />}
                  {meta !== null && (
                    <span className="mono num">{`${isPr ? 'PR ' : ''}#${asText(meta)}`}</span>
                  )}
                  <SafeText text={field(r, m, 'main')} />
                </span>
                <span className="row-sub">
                  <SafeText text={top ? `${top.label} · ${top.detail ?? ''}` : field(r, m, 'sub')} />
                </span>
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

function MapView({ widget, onOpenRecord }: WidgetProps) {
  const m = widget.config
  if (!widget.records.length) return <Empty text="No files mapped yet." />
  return (
    <ul className="rows">
      {widget.records.map((r) => {
        const signal = sortSignals(r.signals ?? [])[0]
        return (
          <li key={r.id}>
            <button type="button" className="row" onClick={() => onOpenRecord(r.id)}>
              <span className="file-kind mono">{asText(field(r, m, 'badge'))}</span>
              <span className="row-text">
                <span className="row-main mono">
                  <SafeText text={field(r, m, 'main')} />
                </span>
                <span className="row-sub">
                  <SafeText text={field(r, m, 'sub')} />
                </span>
                {signal && (
                  <span className="row-signal">
                    <Glyph severity={signal.severity} size={7} />
                    {signal.label.replace(/^\S+ /, '')}
                  </span>
                )}
              </span>
              <span className="chev" aria-hidden="true">
                ›
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

function ChecklistView({ widget, space, ticked }: WidgetProps) {
  const qc = useQueryClient()
  const tick = useMutation({
    mutationFn: ({ r, slot, done }: { r: RecordView; slot: string; done: boolean }) =>
      api.setCell(r.id, slot, done),
    onSettled: () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === space }),
  })
  const m = widget.config
  return (
    <>
      <ul className="plan">
        {widget.records.map((r) => {
          const slot = fieldSlot(r, m, 'done') ?? 'done'
          const done = field(r, m, 'done') === true
          const by = r.set_by?.[slot]
          const note = asText(r.cells.find((c) => c.slot === 'done_note')?.value)
          return (
            <li key={r.id} className={`plan-row${ticked.has(r.id) ? ' is-fresh' : ''}${done ? ' is-done' : ''}`}>
              <button
                type="button"
                role="checkbox"
                aria-checked={done}
                className="box"
                aria-label={asText(field(r, m, 'main'))}
                onClick={() => tick.mutate({ r, slot, done: !done })}
              >
                {done && '✓'}
              </button>
              <span className="row-text">
                <span className="row-main">
                  <SafeText text={field(r, m, 'main')} />
                </span>
                <span className="row-sub">
                  {done && by ? (
                    <>
                      ✓ <b className={actorKind(by.actor) === 'user' ? 'you' : ''}>{actorName(by.actor)}</b> · {clock(by.time)}
                      {note && <> · <SafeText text={note} /></>}
                    </>
                  ) : (
                    <SafeText text={field(r, m, 'sub')} />
                  )}
                </span>
              </span>
            </li>
          )
        })}
      </ul>
      {tick.error && <p className="error-line" role="alert">{describeError(tick.error)}</p>}
    </>
  )
}

function NotesView({ widget }: WidgetProps) {
  const qc = useQueryClient()
  const [text, setText] = useState('')
  const add = useMutation({
    mutationFn: (t: string) => api.createRecord(widget.node_id, 'core.note', { title: t }),
    onSuccess: () => {
      setText('')
      void qc.invalidateQueries()
    },
  })
  const m = widget.config
  return (
    <>
      <ul className="notes">
        {widget.records.map((r) => (
          <li key={r.id}>
            <span className="note-text">
              <SafeText text={field(r, m, 'main')} />
            </span>
            {field(r, m, 'sub') !== null && (
              <span className="row-sub">
                <SafeText text={field(r, m, 'sub')} />
              </span>
            )}
            {r.created && (
              <span className="note-by">
                {actorName(r.created.actor)} · {new Date(r.created.time).toLocaleDateString('en-GB', { weekday: 'short' })}{' '}
                {clock(r.created.time)}
              </span>
            )}
          </li>
        ))}
      </ul>
      <form
        className="note-input"
        onSubmit={(e) => {
          e.preventDefault()
          if (text.trim()) add.mutate(text.trim())
        }}
      >
        <label className="grow">
          <span className="sr-only">Add a note</span>
          <input type="text" value={text} placeholder="Add a note…" onChange={(e) => setText(e.target.value)} maxLength={200} />
        </label>
      </form>
      {add.error && <p className="error-line" role="alert">{describeError(add.error)}</p>}
    </>
  )
}

/** Undesigned: rows by columns. Columns are the field map's parts in use,
 * or the first five slots that have values. */
function TableView({ widget, onOpenRecord }: WidgetProps) {
  if (!widget.records.length) return <Empty text="Nothing here yet." />
  const m = widget.config
  const mapped = (['meta', 'main', 'sub', 'badge'] as const).filter((p) => m[p]).map((p) => m[p]!)
  const slots =
    mapped.length > 0
      ? mapped
      : [...new Set(widget.records.flatMap((r) => r.cells.filter((c) => c.value !== null && c.kind !== 'code').map((c) => c.slot)))].slice(0, 5)
  return (
    <table className="widget-table">
      <thead>
        <tr>
          {slots.map((s) => (
            <th key={s}>{s.replace(/_/g, ' ')}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {widget.records.map((r) => (
          <tr key={r.id} onClick={() => onOpenRecord(r.id)} className="clickable">
            {slots.map((s) => {
              const c = r.cells.find((x) => x.slot === s)
              return (
                <td key={s}>
                  {c?.value === null || c === undefined ? <span className="faint">—</span> : <SafeText text={c.kind === 'boolean' ? (c.value ? 'yes' : 'no') : c.value} />}
                </td>
              )
            })}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Undesigned: one number. Done of total when the records have a done slot, else a count. */
function MetricView({ widget }: WidgetProps) {
  const m = widget.config
  const total = widget.records.length
  const withDone = widget.records.filter((r) => fieldSlot(r, m, 'done'))
  const done = withDone.filter((r) => field(r, m, 'done') === true).length
  return (
    <div className="metric">
      <span className="metric-value">{withDone.length ? `${done} of ${total}` : total}</span>
      <span className="muted">{withDone.length ? 'done' : total === 1 ? 'record' : 'records'}</span>
    </div>
  )
}

export function WidgetView(props: WidgetProps) {
  const { widget } = props
  const attention = widget.records.some((r) => (r.signals ?? []).some((s) => s.severity !== 'changed'))
  if (widget.view === 'checklist') {
    const done = widget.records.filter((r) => field(r, widget.config, 'done') === true).length
    const total = widget.records.length
    return (
      <Frame
        widget={widget}
        attention={false}
        extra={
          <>
            <span className="plan-count">
              {done} of {total}
            </span>
            <span className="progress" aria-hidden="true">
              <span style={{ width: total ? `${(100 * done) / total}%` : 0 }} />
            </span>
          </>
        }
        footer={[provenance(props.widget), 'ticks are logged as events'].filter(Boolean).join(' · ')}
      >
        <ChecklistView {...props} />
      </Frame>
    )
  }
  const body = {
    card: <CardView {...props} />,
    list: <ListView {...props} />,
    map: <MapView {...props} />,
    notes: <NotesView {...props} />,
    table: <TableView {...props} />,
    metric: <MetricView {...props} />,
    checklist: null,
  }[widget.view]
  return (
    <Frame
      widget={widget}
      attention={attention && widget.view === 'card'}
      extra={widget.view === 'notes' ? <span className="plan-count">{widget.records.length}</span> : undefined}
    >
      {body}
    </Frame>
  )
}
