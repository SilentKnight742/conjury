/**
 * The block renderer: one component per block in docs/design/blocks.md,
 * driven only by the data the API returns for an object (its block key and
 * its fields). A space is made only of these; a key with no block draws
 * "Not possible yet". No lumen screen is built by hand.
 */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client'
import type { CanvasObject } from '../api/types'
import { SafeText } from '../ui/SafeText'
import { MapGraph } from './MapCards'
import { rows, text, timeAgo, val } from './fields'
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
      <Footer><SafeText text={obj.made_by} /></Footer>
    </>
  )
}

export function StepBlock({ obj }: BlockProps) {
  const f = obj.fields
  return (
    <>
      <Head badge={<Badge>{String(val(f, 'number') ?? '')}</Badge>} title={<SafeText text={text(f, 'title')} />} tags={obj.tags} />
      <Body clamp={3}><SafeText text={text(f, 'description')} /></Body>
      <Footer><SafeText text={obj.made_by} /></Footer>
    </>
  )
}

export function IssueBlock({ obj }: BlockProps) {
  const f = obj.fields
  return (
    <>
      <Head badge={<Badge>#{String(val(f, 'number') ?? '')}</Badge>} title={<SafeText text={text(f, 'title')} />} tags={obj.tags} />
      <SignalLine signal={obj.signal} />
      {text(f, 'summary') && <Body clamp={2}><SafeText text={text(f, 'summary').split('\n')[0]} /></Body>}
      <Footer><SafeText text={obj.made_by} /></Footer>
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
      <Footer><SafeText text={obj.made_by} /></Footer>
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
      <Footer><SafeText text={obj.made_by} /></Footer>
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
      <Footer><SafeText text={obj.made_by} /></Footer>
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

export function CommitBlock({ obj, ctx }: BlockProps) {
  const f = obj.fields
  const when = Date.parse(text(f, 'when'))
  return (
    <>
      <Head badge={<Badge>{text(f, 'sha').slice(0, 6) || 'commit'}</Badge>} title={<SafeText text={text(f, 'what')} />} tags={obj.tags} />
      <Footer>
        <SafeText text={[text(f, 'who'), Number.isNaN(when) ? '' : timeAgo(when, ctx.now)].filter(Boolean).join(' · ')} />
      </Footer>
    </>
  )
}

export function MapBlock({ obj, ctx }: BlockProps) {
  const node = obj.target?.id
  const layer = useQuery({ queryKey: ['layer', node], queryFn: () => api.layer(node!), enabled: node !== undefined })
  const kids = layer.data?.children ?? []
  return (
    <div className="cj-mapobj">
      <div className="cj-mapobj-head">
        <span className="cj-mapobj-title">MAP</span>
        <span className="cj-meta-left">
          {kids.length} {kids.length === 1 ? 'area' : 'areas'} of <SafeText text={layer.data?.node.title ?? ''} /> · click one to go into its canvas
        </span>
        <button type="button" className="cj-btn is-quiet" onPointerDown={(e) => e.stopPropagation()} onClick={ctx.onFullMap}>
          ⤢ Full map <kbd>M</kbd>
        </button>
      </div>
      <div className="cj-mapobj-body">
        {layer.data && <MapGraph cards={kids} edges={layer.data.edges} onOpen={ctx.onEnter} />}
      </div>
    </div>
  )
}

export function FogBlock({ obj }: BlockProps) {
  return <div className="cj-fog" style={{ height: Number(val(obj.fields, 'height') ?? 64) }} aria-label="Not read yet" />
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
