/**
 * Inside a node (07): its canvas of widgets (and child nodes), a record
 * window for any row, and the node's chat minimised to a pill.
 */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import { Activity } from '../canvas/Activity'
import { Board } from '../canvas/Board'
import { RecordWindow } from '../canvas/RecordWindow'
import { Chat } from '../chat/Chat'
import { useLive } from '../live/context'
import { LiveSpace } from '../live/LiveSpace'
import { agentPill } from '../live/pill'
import { useSpace } from '../live/useSpace'
import { FloatingWindow } from '../shell/FloatingWindow'
import { Header } from '../shell/Header'
import { ChatIcon } from '../ui/bits'

export function NodeRoute() {
  const params = useParams()
  const space = Number(params.space)
  const node = Number(params.node)
  return (
    <LiveSpace space={space} key={space}>
      <NodeBody space={space} node={node} />
    </LiveSpace>
  )
}

function NodeBody({ space, node }: { space: number; node: number }) {
  const navigate = useNavigate()
  const live = useLive()
  const [record, setRecord] = useState<number | null>(null)
  const { status, questions } = useSpace(space)
  const canvas = useQuery({ queryKey: ['canvas', space, node], queryFn: () => api.canvas(node) })
  const messages = useQuery({ queryKey: ['messages', space, node], queryFn: () => api.messages(node) })
  if (canvas.error || status.error)
    return (
      <main className="center-page">
        <section className="panel" role="alert">
          <h1>Can't open this node</h1>
          <p className="muted">{describeError(canvas.error ?? status.error)}</p>
        </section>
      </main>
    )
  if (!canvas.data || !status.data) return <div className="loading" aria-busy="true" />
  const c = canvas.data
  const st = status.data
  const empty = !c.widgets.length && !c.children.length && !c.ghosts.length
  return (
    <div className="screen">
      <Header
        crumbs={c.path.map((p, i) => ({ label: p.title, to: i < c.path.length - 1 ? (p.id === space ? `/spaces/${space}` : `/spaces/${space}/nodes/${p.id}`) : undefined }))}
        repo={st.brief.repo}
        pill={agentPill(st, questions.data ?? [])}
      />
      <main className="canvas-page">
        <Board
          space={space}
          canvas={c}
          connected={st.agent.connected}
          building={false}
          fresh={live.fresh}
          writing={live.writing}
          ticked={live.ticked}
          onEnter={(n) => navigate(`/spaces/${space}/nodes/${n}`)}
          onOpenRecord={setRecord}
          overlay={
            empty ? (
              <div className="empty-node">
                <strong>Nothing in {c.node.title} yet</strong>
                <span className="muted">
                  {c.lead ? <>It will hold: {c.lead}.</> : 'It fills in as the agent builds.'} Empty by design until then.
                </span>
                {c.item !== null && <span className="faint small">Approved in the outline · created empty, by design</span>}
                <span className="empty-actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    aria-disabled={!st.agent.connected}
                    onClick={() =>
                      st.agent.connected &&
                      void api.send(node, `Please fill ${c.node.title} as approved in the outline.`).then(() => messages.refetch())
                    }
                  >
                    Ask Claude Code to fill it
                  </button>
                  <button type="button" className="btn" onClick={() => navigate(`/spaces/${space}`)}>
                    Back to the space
                  </button>
                </span>
              </div>
            ) : null
          }
        />
        <FloatingWindow
          storeKey={`conjury.win.chat.${node}`}
          title="Chat"
          icon={<ChatIcon />}
          meta={<span className="faint">· {c.node.title} · the agent here sees this node only</span>}
          pill={`${c.node.title} · ${messages.data?.length ?? 0} messages`}
          width={440}
          height={560}
          at={{ left: 40, bottom: 20 }}
          minimised
        >
          <Chat space={space} node={node} title={c.node.title} connected={st.agent.connected} scope="the agent here sees this node only" head={false} />
        </FloatingWindow>
        <Activity
          space={space}
          status={st}
          titles={new Map([[node, c.node.title]])}
          rootDone
          minimised
          node={{ id: node, title: c.node.title }}
        />
        {record !== null && <RecordWindow id={record} nodeTitle={c.node.title} onClose={() => setRecord(null)} />}
      </main>
    </div>
  )
}
