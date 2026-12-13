/** Connect (or reconnect) an agent to an existing space. */
import { useParams } from 'react-router'
import { describeError } from '../api/errors'
import { LiveSpace } from '../live/LiveSpace'
import { agentPill } from '../live/pill'
import { useSpace } from '../live/useSpace'
import { Header } from '../shell/Header'
import { BriefCard, ConnectCard, SpaceSummaryCard } from './Setup'

export function ConnectRoute() {
  const space = Number(useParams().space)
  return (
    <LiveSpace space={space} key={space}>
      <Body space={space} />
    </LiveSpace>
  )
}

function Body({ space }: { space: number }) {
  const { status, questions } = useSpace(space)
  if (status.error) return <p className="error-line" role="alert">{describeError(status.error)}</p>
  if (!status.data) return <div className="loading" aria-busy="true" />
  return (
    <div className="screen">
      <Header crumbs={[{ label: status.data.space.title, to: `/spaces/${space}` }, { label: 'Connect' }]} pill={agentPill(status.data, questions.data ?? [])} />
      <main className="setup dotted">
        <div className="setup-pair">
          {status.data.outline.approved ? <SpaceSummaryCard status={status.data} /> : <BriefCard status={status.data} />}
          <ConnectCard space={space} status={status.data} fresh={null} />
        </div>
      </main>
    </div>
  )
}
