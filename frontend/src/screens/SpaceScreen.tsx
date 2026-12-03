/**
 * A space: while it is being set up, the brief, questions and outline
 * (screens 01-03); once an outline is approved, the canvas (04-06): node
 * cards with attention, dashed cards for what is approved but not built,
 * the build pill, a needs-you card when the agent asks something mid-build,
 * and the Activity window. Everything stays live over the event stream.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { Canvas, NewConnection, Question, SpaceStatus } from '../api/types'
import { Activity } from '../canvas/Activity'
import { Board } from '../canvas/Board'
import { DeleteRequests, DisconnectedToast, RefusedToast, RootChat } from '../canvas/Overlays'
import { RecordWindow } from '../canvas/RecordWindow'
import { useLive } from '../live/context'
import { LiveSpace } from '../live/LiveSpace'
import { agentPill } from '../live/pill'
import { useSpace } from '../live/useSpace'
import { Header, Steps } from '../shell/Header'
import { topSeverity } from '../lib/format'
import { Glyph, LockIcon, RollupChips } from '../ui/bits'
import { SafeText } from '../ui/SafeText'
import { BriefCard, ConnectCard, OutlineReview, Questions } from './Setup'

function ErrorPanel({ error }: { error: unknown }) {
  return (
    <main className="center-page">
      <section className="panel" role="alert">
        <h1>Can't open this space</h1>
        <p className="muted">{describeError(error)}</p>
        <a className="btn" href="/">All spaces</a>
      </section>
    </main>
  )
}

export function SpaceRoute() {
  const space = Number(useParams().space)
  return (
    <LiveSpace space={space} key={space}>
      <SpaceBody space={space} />
    </LiveSpace>
  )
}

function SpaceBody({ space }: { space: number }) {
  const { status, questions } = useSpace(space)
  const location = useLocation()
  const outlines = useQuery({ queryKey: ['outlines', space], queryFn: () => api.outlines(space) })
  if (status.error) return <ErrorPanel error={status.error} />
  if (!status.data || !questions.data || !outlines.data) return <div className="loading" aria-busy="true" />
  const st = status.data
  const pill = agentPill(st, questions.data)
  const fresh = (location.state as { connection?: NewConnection } | null)?.connection ?? null
  if (st.outline.approved)
    return <SpaceCanvas space={space} status={st} questions={questions.data} pill={pill} />
  const pending = outlines.data.find((o) => o.status === 'proposed')
  const asked = questions.data.length > 0
  const step = pending ? 2 : asked ? 1 : 0
  return (
    <div className="screen">
      <Header crumbs={[{ label: 'Conjury', to: '/' }, { label: st.space.title }]} center={<Steps at={step} />} pill={pill} />
      <main className="setup dotted">
        {pending ? (
          <OutlineReview space={space} outline={pending} status={st} questions={questions.data} />
        ) : asked && st.agent.connected ? (
          <Questions space={space} questions={questions.data} status={st} />
        ) : (
          <div className="setup-pair">
            <BriefCard status={st} />
            <ConnectCard space={space} status={st} fresh={fresh} />
          </div>
        )}
      </main>
    </div>
  )
}

/** The needs-you card: questions the agent asks mid-build (the pick). */
function NeedsYou({ space, questions }: { space: number; questions: Question[] }) {
  const qc = useQueryClient()
  const answer = useMutation({
    mutationFn: ({ id, choice }: { id: number; choice: string }) => api.answer(id, choice),
    onSettled: () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === space }),
  })
  const q = questions[0]
  return (
    <section className="needs-you" aria-label={q.text}>
      <header>
        <Glyph severity="needs_you" size={9} />
        <span>
          <strong><SafeText text={q.text} /></strong>
          {q.why && <span className="muted"><SafeText text={q.why} /></span>}
        </span>
      </header>
      <ul role="radiogroup" aria-label={q.text}>
        {q.choices.map((c) => {
          const m = c.match(/^(#\d+)\s+(.*)$/)
          return (
            <li key={c}>
              <span>
                {m ? (
                  <>
                    <span className="mono faint">{m[1]}</span> <strong><SafeText text={m[2]} /></strong>
                  </>
                ) : (
                  <strong><SafeText text={c} /></strong>
                )}
              </span>
              <button type="button" role="radio" aria-checked={false} className="btn" onClick={() => answer.mutate({ id: q.id, choice: c })}>
                Pick
              </button>
            </li>
          )
        })}
      </ul>
      {answer.error && <p className="error-line" role="alert">{describeError(answer.error)}</p>}
    </section>
  )
}

function SpaceCanvas({ space, status, questions, pill }: { space: number; status: SpaceStatus; questions: Question[]; pill: ReturnType<typeof agentPill> }) {
  const navigate = useNavigate()
  const live = useLive()
  const [record, setRecord] = useState<number | null>(null)
  const canvas = useQuery<Canvas>({ queryKey: ['canvas', space, space], queryFn: () => api.canvas(space) })
  if (canvas.error) return <ErrorPanel error={canvas.error} />
  const o = status.outline
  const building = o.built < o.nodes || pill.tone === 'busy'
  const open = questions.filter((q) => !q.answer)
  const titles = new Map((canvas.data?.children ?? []).map((c) => [c.id, c.title]))
  titles.set(space, status.space.title)
  const rollup = canvas.data?.rollup
  const done = !building && open.length === 0
  return (
    <div className="screen">
      <Header crumbs={[{ label: status.space.title }]} repo={status.brief.repo} pill={pill} summary={status.summary} />
      <main className="canvas-page">
        {canvas.data && (
          <Board
            space={space}
            canvas={canvas.data}
            connected={status.agent.connected}
            building={building}
            fresh={live.fresh}
            writing={live.writing}
            ticked={live.ticked}
            onEnter={(n) => navigate(`/spaces/${space}/nodes/${n}`)}
            onOpenRecord={setRecord}
            overlay={
              done && rollup && topSeverity(rollup) ? (
                <RollupChips rollup={rollup}>
                  <span className="hint">Click a node to preview it in place.</span>
                </RollupChips>
              ) : (
                <div className="build-pill" role="status">
                  <LockIcon />
                  {status.agent.connected
                    ? `Building your approved outline · ${o.built} of ${o.nodes} nodes · writes outside it are refused`
                    : `Claude Code disconnected · build paused · ${o.built} of ${o.nodes} nodes`}
                </div>
              )
            }
          />
        )}
        {open.length > 0 && status.agent.connected && <NeedsYou space={space} questions={open} />}
        <Activity space={space} status={status} titles={titles} rootDone={!!status.summary || (canvas.data?.widgets.length ?? 0) > 0} minimised={done} />
        <RootChat space={space} status={status} nodes={canvas.data?.children.length ?? 0} />
        <DeleteRequests space={space} />
        <div className="toasts">
          <RefusedToast space={space} connected={status.agent.connected} />
          <DisconnectedToast space={space} status={status} />
        </div>
        {record !== null && <RecordWindow id={record} nodeTitle={status.space.title} onClose={() => setRecord(null)} />}
      </main>
    </div>
  )
}
