/**
 * A space: while it is being set up, the brief, questions and outline
 * (carried over from G3); once an outline is approved, the frame at the
 * layer in the URL (the root by default). Everything stays live over the
 * event stream.
 */
import { useQuery } from '@tanstack/react-query'
import { useLocation, useParams } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { NewConnection } from '../api/types'
import { LiveSpace } from '../live/LiveSpace'
import { agentPill } from '../live/pill'
import { useSpace } from '../live/useSpace'
import { BriefCard, ConnectCard, OutlineReview, Questions } from '../screens/Setup'
import { Header, Steps } from '../shell/Header'
import { Frame } from './Frame'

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
  const params = useParams()
  const space = Number(params.space)
  const node = params.node ? Number(params.node) : space
  return (
    <LiveSpace space={space} key={space}>
      <SpaceBody space={space} node={node} />
    </LiveSpace>
  )
}

function SpaceBody({ space, node }: { space: number; node: number }) {
  const { status, questions } = useSpace(space)
  const location = useLocation()
  const outlines = useQuery({ queryKey: ['outlines', space], queryFn: () => api.outlines(space) })
  if (status.error) return <ErrorPanel error={status.error} />
  if (!status.data || !questions.data || !outlines.data) return <div className="loading" aria-busy="true" />
  const st = status.data
  if (st.outline.approved) return <Frame key={node} space={space} node={node} status={st} />
  const pill = agentPill(st, questions.data)
  const fresh = (location.state as { connection?: NewConnection } | null)?.connection ?? null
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
