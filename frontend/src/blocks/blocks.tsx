/**
 * The block renderer: one component per block in docs/design/blocks.md,
 * driven only by the data the API returns for an object (its block key and
 * its fields). A space is made only of these; a key with no block draws
 * "Not possible yet". No lumen screen is built by hand.
 */
import { useQuery } from '@tanstack/react-query'
import { useLayoutEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { CanvasObject, Fields } from '../api/types'
import { shortDate } from '../lib/format'
import { SafeText } from '../ui/SafeText'
import { MapGraph } from './MapCards'
import { maker, rows, text, val } from './fields'
import { Badge, Body, Footer, Head, SignalLine } from './parts'

export interface BlockContext {
  now: number
  /** Go into a node (a MAP card, a node card). */
  onEnter: (node: number) => void
  /** Open the full map (the MAP object's button). */
  onFullMap: () => void
}

export type BlockProps = { obj: CanvasObject; ctx: BlockContext }

const ext = (name: string) => {
  const m = name.match(/\.([a-z0-9]{1,5})$/i)
  return m ? m[1].toLowerCase() : ''
}

export function FileBlock({ obj }: BlockProps) {
  const f = obj.fields
  const name = text(f, 'name', 'title', 'path')
  const kind = text(f, 'kind', 'language') || ext(name) || 'file'
  return (
    <>
      <Head mono badge={<Badge>{kind.slice(0, 5)}</Badge>} title={<SafeText text={name} />} tags={obj.tags} />
      <SignalLine signal={obj.signal} />
      {text(f, 'role', 'summary') && <Body clamp={2}><SafeText text={text(f, 'role', 'summary')} /></Body>}
    </>
  )
}

function CodeLines({ code, start }: { code: string; start?: number }) {
  const lines = code.split('\n').slice(0, 12)
  return (
    <pre className="cj-code">
      {lines.map((l, i) => (
        <span key={i} className="cj-codeline">
          {start !== undefined && <span className="cj-lineno">{start + i}</span>}
          {l || ' '}
          {'\n'}
        </span>
      ))}
    </pre>
  )
}

export function CodeBlock({ obj }: BlockProps) {
  const f = obj.fields
  const path = text(f, 'path')
  return (
    <>
      <Head title={<SafeText text={text(f, 'title')} />} meta={path ? <span className="mono"><SafeText text={path} /></span> : undefined} tags={obj.tags} />
      <CodeLines code={text(f, 'code')} />
    </>
  )
}

function CopyButton({ value }: { value: string }) {
  const [done, setDone] = useState(false)
  return (
    <button
      type="button"
      className="cj-copy"
      onPointerDown={(e) => e.stopPropagation()}
      onClick={() => {
        void navigator.clipboard?.writeText(value).then(() => setDone(true), () => undefined)
      }}
    >
      {done ? 'Copied' : 'Copy'}
    </button>
  )
}

export function CommandBlock({ obj }: BlockProps) {
  const f = obj.fields
  const cmd = text(f, 'detail', 'code')
  return (
    <>
      <Head title={<SafeText text={text(f, 'title')} />} meta={<CopyButton value={cmd} />} tags={obj.tags} />
      <pre className="cj-code is-command"><SafeText text={cmd} /></pre>
    </>
  )
}

export function NoteBlock({ obj }: BlockProps) {
  const f = obj.fields
  return (
    <>
      <p className="cj-note-text"><SafeText text={text(f, 'title')} /></p>
      {text(f, 'body') && <p className="cj-note-text"><SafeText text={text(f, 'body')} /></p>}
      <Footer>note · you</Footer>
    </>
  )
}

export function ExplanationBlock({ obj }: BlockProps) {
  const f = obj.fields
  return (
    <>
      <Head badge={<Badge filled>?</Badge>} title={<SafeText text={text(f, 'question')} />} tags={obj.tags} />
      <Body><SafeText text={text(f, 'answer')} /></Body>
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}

export function StepBlock({ obj }: BlockProps) {
  const f = obj.fields
  return (
    <>
      <Head badge={<Badge>{String(val(f, 'number') ?? '')}</Badge>} title={<SafeText text={text(f, 'title')} />} tags={obj.tags} />
      <Body clamp={3}><SafeText text={text(f, 'description')} /></Body>
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}

export function IssueBlock({ obj }: BlockProps) {
  const f = obj.fields
  return (
    <>
      <Head badge={<Badge>#{String(val(f, 'number') ?? '')}</Badge>} title={<SafeText text={text(f, 'title')} />} tags={obj.tags} />
      <SignalLine signal={obj.signal} />
      {text(f, 'summary', 'relation') && <Body clamp={2}><SafeText text={text(f, 'summary', 'relation').split('\n')[0]} /></Body>}
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}

function Rows({ items }: { items: { label: string; value: string; tone?: string }[] }) {
  return (
    <ul className="cj-rows">
      {items.map((r, i) => (
        <li key={i}>
          <span>
            {r.tone && <span className={`cj-glyph is-${r.tone} cj-rowglyph`} aria-hidden="true" />}
            <SafeText text={r.label} />
          </span>
          {r.value && <span className="cj-rowval"><SafeText text={r.value} /></span>}
        </li>
      ))}
    </ul>
  )
}

export function ListBlock({ obj }: BlockProps) {
  const f = obj.fields
  return (
    <>
      <Head title={<SafeText text={text(f, 'title')} />} tags={obj.tags} />
      <Rows items={rows(f, 'rows')} />
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}

export function TrackerBlock({ obj }: BlockProps) {
  const f = obj.fields
  const p = Number(val(f, 'progress') ?? 0)
  const items = rows(f, 'rows').map((r) => {
    const state = r.value.toLowerCase()
    if (state === 'done') return { label: `✓ ${r.label}`, value: '' }
    if (state === 'blocked') return { label: r.label, value: 'blocked', tone: 'fail' }
    return { label: r.label, value: r.value }
  })
  return (
    <>
      <Head badge={<Badge filled>■</Badge>} title={<SafeText text={text(f, 'title')} />} meta={<SafeText text={text(f, 'meta')} />} tags={obj.tags} />
      <div className="cj-progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(Math.min(1, Math.max(0, p)) * 100)}>
        <span style={{ width: `${Math.min(1, Math.max(0, p)) * 100}%` }} />
      </div>
      <Rows items={items} />
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}

export function PersonBlock({ obj }: BlockProps) {
  const f = obj.fields
  const handle = text(f, 'handle')
  return (
    <>
      <Head badge={<Badge filled>{handle.replace(/^@/, '').slice(0, 2)}</Badge>} title={<SafeText text={handle} />} tags={obj.tags} />
      <Body clamp={2}><SafeText text={text(f, 'role')} /></Body>
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}

export function ExcerptBlock({ obj }: BlockProps) {
  const f = obj.fields
  const title = text(f, 'title', 'path')
  return (
    <>
      <Head mono badge={<Badge>{ext(title) || 'doc'}</Badge>} title={<SafeText text={title} />} tags={obj.tags} />
      <Body clamp={3}><SafeText text={text(f, 'text')} /></Body>
      <Footer>excerpt · from the repo</Footer>
    </>
  )
}

/** What a change is, for its badge: a release, a PR or issue, or a commit (its sha). */
function changeBadge(f: Fields): string {
  const kind = text(f, 'kind')
  if (kind === 'release') return 'release'
  if (kind === 'pr') return 'PR'
  if (kind === 'issue') return 'issue'
  return text(f, 'sha').slice(0, 7) || 'commit'
}

export function CommitBlock({ obj }: BlockProps) {
  const f = obj.fields
  const when = Date.parse(text(f, 'when'))
  return (
    <>
      <Head mono={!!text(f, 'sha') && text(f, 'kind') !== 'release'} badge={<Badge>{changeBadge(f)}</Badge>} title={<SafeText text={text(f, 'what')} />} tags={obj.tags} />
      <Footer>
        <SafeText text={[text(f, 'who'), Number.isNaN(when) ? '' : shortDate(when)].filter(Boolean).join(' · ')} />
      </Footer>
    </>
  )
}

export function MapBlock({ obj, ctx }: BlockProps) {
  const node = obj.target?.id
  const layer = useQuery({ queryKey: ['layer', node], queryFn: () => api.layer(node!), enabled: node !== undefined })
  const kids = layer.data?.children ?? []
  const title = layer.data?.node.title ?? ''
  // The graph scales down to the object's width: no card runs off its edge.
  const bodyRef = useRef<HTMLDivElement>(null)
  const [bodyW, setBodyW] = useState<number | undefined>(undefined)
  useLayoutEffect(() => {
    const el = bodyRef.current
    if (!el) return
    const measure = () => {
      const cs = getComputedStyle(el)
      setBodyW(el.clientWidth - parseFloat(cs.paddingLeft || '0') - parseFloat(cs.paddingRight || '0'))
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  // Name what is inside by its kind ("4 areas", "3 parts"); a node with
  // nothing inside yet draws its own card rather than an empty map.
  const kind = kids[0]?.kind.split('.').pop() ?? 'node'
  const noun = kind === 'area' || kind === 'part' ? kind : 'node'
  const cards = kids.length ? kids : layer.data ? [layer.data.node] : []
  return (
    <div className="cj-mapobj">
      <div className="cj-mapobj-head">
        <span className="cj-mapobj-title">MAP</span>
        <span className="cj-meta-left">
          {kids.length ? (
            <>
              {kids.length} {kids.length === 1 ? noun : `${noun}s`} of <SafeText text={title} /> · click one to go into its canvas
            </>
          ) : (
            <>
              <SafeText text={title} /> · nothing mapped inside yet · click to go in
            </>
          )}
        </span>
        <button type="button" className="cj-btn is-quiet" onPointerDown={(e) => e.stopPropagation()} onClick={ctx.onFullMap}>
          ⤢ Full map <kbd>M</kbd>
        </button>
      </div>
      <div className="cj-mapobj-body" ref={bodyRef}>
        {layer.data && <MapGraph cards={cards} edges={kids.length ? layer.data.edges : []} onOpen={ctx.onEnter} maxWidth={bodyW} />}
      </div>
    </div>
  )
}

export function FogBlock({ obj }: BlockProps) {
  const name = text(obj.fields, 'name')
  return (
    <div className={`cj-fog${name ? ' has-name' : ''}`} style={{ height: Number(val(obj.fields, 'height') ?? 64) }} aria-label={name ? `${name}, not read yet` : 'Not read yet'}>
      {name && <span className="cj-fog-name mono"><SafeText text={name} /></span>}
    </div>
  )
}

export function NotPossible({ obj }: BlockProps) {
  return (
    <>
      <Head badge={<Badge>?</Badge>} title="Not possible yet" />
      <Body>
        No block <span className="mono"><SafeText text={obj.block} /></span> to draw this.
      </Body>
    </>
  )
}

/** A file's lines with Explainer marks (a temporary section's one object). */
export function CodeFileBlock({ obj }: BlockProps) {
  const f = obj.fields
  const path = text(f, 'path')
  const start = Number(val(f, 'start_line') ?? 1)
  const lines = text(f, 'code').split('\n').slice(0, 40)
  const marks = new Map(
    text(f, 'marks')
      .split(',')
      .map((m) => m.split(':').map((x) => Number(x.trim())))
      .filter(([l, n]) => Number.isFinite(l) && Number.isFinite(n))
      .map(([l, n]) => [l, n] as const),
  )
  return (
    <>
      <Head
        mono
        badge={<Badge>{ext(path) || 'file'}</Badge>}
        title={<SafeText text={path} />}
        meta={`lines ${start}–${start + lines.length - 1}`}
        tags={obj.tags}
      />
      <pre className="cj-code is-file">
        {lines.map((l, i) => {
          const n = start + i
          const mark = marks.get(n)
          return (
            <span key={i} className={`cj-codeline${mark ? ' is-marked' : ''}`}>
              <span className="cj-lineno">{n}</span>
              <span className="cj-mark">{mark ? <span className="cj-markdot">{mark}</span> : null}</span>
              {l || ' '}
              {'\n'}
            </span>
          )
        })}
      </pre>
      <Footer>
        <SafeText text={obj.made_by ? maker(obj.made_by) : 'Explainer'} /> · {marks.size} {marks.size === 1 ? 'mark' : 'marks'}
      </Footer>
    </>
  )
}

const JOB_STATE: Record<string, string> = { d: 'done', f: 'fail', w: 'watch', r: 'running', n: 'none' }

/** The latest CI runs on a branch, live, failing one first. */
export function CiBlock({ obj }: BlockProps) {
  const f = obj.fields
  const jobs = text(f, 'jobs').split(/\s+/).filter(Boolean)
  const runs = text(f, 'runs')
    .split('\n')
    .map((l) => l.split(' · '))
    .filter((p) => p.length >= 3)
    .slice(0, 12)
  const failing = text(f, 'failing')
  const issue = val(f, 'failing_issue')
  return (
    <>
      <Head badge={<Badge>CI</Badge>} title={<SafeText text={text(f, 'title')} />} meta={<SafeText text={text(f, 'live')} />} tags={obj.tags} />
      {failing && (
        <div className="cj-cifail">
          <span className="cj-glyph is-fail" aria-hidden="true" />
          <SafeText text={failing} />
          {issue !== undefined && <span className="cj-cifail-link">#{String(issue)} →</span>}
        </div>
      )}
      <div className="cj-cirow is-head">
        <span className="cj-ci-sha">commit</span>
        <span className="cj-ci-msg" />
        <span className="cj-ci-jobs">
          {jobs.map((j, i) => (
            <span key={i} className="cj-ci-joblabel">
              <SafeText text={j.slice(0, 2)} />
            </span>
          ))}
        </span>
        <span className="cj-ci-status" />
      </div>
      {runs.map((r, i) => (
        <div key={i} className="cj-cirow">
          <span className="cj-ci-sha mono"><SafeText text={r[0].slice(0, 7)} /></span>
          <span className="cj-ci-msg"><SafeText text={r[1]} /></span>
          <span className="cj-ci-jobs">
            {[...(r[2] ?? '')].slice(0, jobs.length || 8).map((c, j) => (
              <span key={j} className={`cj-job is-${JOB_STATE[c] ?? 'none'}`} />
            ))}
          </span>
          <span className="cj-ci-status"><SafeText text={r[3] ?? ''} /></span>
        </div>
      ))}
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}

/** A change the agent made in your clone during a task (blocks.md: Diff). */
export function DiffBlock({ obj }: BlockProps) {
  const f = obj.fields
  const path = text(f, 'path')
  const added = val(f, 'added')
  const removed = val(f, 'removed')
  const lines = text(f, 'diff')
    .split('\n')
    .filter((l) => !l.startsWith('+++') && !l.startsWith('---') && !l.startsWith('diff --git') && !l.startsWith('index '))
  const shown = lines.slice(0, 12)
  return (
    <>
      <Head
        mono
        badge={<Badge>diff</Badge>}
        title={<SafeText text={path} />}
        meta={<span className="mono">+{String(added ?? 0)} −{String(removed ?? 0)}</span>}
        tags={obj.tags}
      />
      <pre className="cj-code cj-diff">
        {shown.map((l, i) => {
          const kind = l.startsWith('@@') ? 'hunk' : l.startsWith('+') ? 'add' : l.startsWith('-') ? 'del' : 'ctx'
          return (
            <span key={i} className={`cj-codeline is-${kind}`}>
              {kind === 'add' || kind === 'del' ? <span className="cj-diffsign">{l[0] === '-' ? '−' : '+'}</span> : null}
              <span className="cj-difftext">{(kind === 'add' || kind === 'del' ? l.slice(1) : l) || ' '}</span>
              {'\n'}
            </span>
          )
        })}
      </pre>
      {lines.length > shown.length && <div className="cj-meta-left">{lines.length - shown.length} more lines</div>}
      {text(f, 'reason') && <Body clamp={2}><SafeText text={text(f, 'reason')} /></Body>}
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}

/** The result of a test run during a task (blocks.md: Test card). */
export function TestRunBlock({ obj }: BlockProps) {
  const f = obj.fields
  const all = text(f, 'rows')
    .split('\n')
    .map((l) => l.split(' · '))
    .filter((p) => p.length >= 2)
  const failing = all.filter((p) => p[1] === 'failed' || p[1] === 'error')
  const others = all.filter((p) => !(p[1] === 'failed' || p[1] === 'error'))
  const shownOthers = failing.length ? [] : others.slice(0, 6)
  const rest = others.length - shownOthers.length
  return (
    <>
      <Head badge={<Badge>test</Badge>} title={<SafeText text={text(f, 'title')} />} tags={obj.tags} />
      <SignalLine signal={obj.signal} />
      <div className="cj-testrows">
        {failing.map((p, i) => (
          <div key={`f${i}`} className="cj-testrow is-fail">
            <span className="cj-testmark">✗</span>
            <span className="mono"><SafeText text={p[0]} /></span>
            {p[2] && <span className="cj-testwhy"><SafeText text={p.slice(2).join(' · ')} /></span>}
          </div>
        ))}
        {shownOthers.map((p, i) => (
          <div key={`p${i}`} className="cj-testrow">
            <span className="cj-testmark">{p[1] === 'skipped' ? '–' : '✓'}</span>
            <span className="mono"><SafeText text={p[0]} /></span>
          </div>
        ))}
        {rest > 0 && (
          <div className="cj-testrow is-rest">
            <span className="cj-testmark">✓</span>
            <span>{rest} other{rest === 1 ? '' : 's'}</span>
          </div>
        )}
      </div>
      <Footer><SafeText text={maker(obj.made_by)} /></Footer>
    </>
  )
}
