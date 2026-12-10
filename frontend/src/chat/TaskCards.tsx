/**
 * Working on code, in the thread (undesigned; built from the kit's message
 * cards): the task the agent proposed and its files (approve or decline),
 * starting the task session in your clone, an edit outside the task's files
 * (approve or decline), and the handoff with the files Conjury flags outside
 * the scope and the commands you run to push and open the PR.
 * Every value from the agent or the clone is SafeText.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client'
import type { HandoffCard, ScopeCard, TaskCard, TaskSession } from '../api/types'
import { SafeText } from '../ui/SafeText'

const STATUS: Record<TaskCard['status'], string> = {
  proposed: 'waiting for you',
  approved: 'approved · start the session',
  declined: 'declined',
  running: 'running in your clone',
  handed_off: 'ready for your review',
}

function useRefresh(space: number) {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === space })
}

function Files({ files, flagged = [] }: { files: string[]; flagged?: string[] }) {
  return (
    <ul className="cj-msgcard-files">
      {files.map((f) => (
        <li key={f} className={flagged.includes(f) ? 'is-flagged' : undefined}>
          <code>
            <SafeText text={f} />
          </code>
          {flagged.includes(f) && <span className="cj-caps"> outside the task</span>}
        </li>
      ))}
    </ul>
  )
}

function Session({ task }: { task: TaskCard }) {
  const [session, setSession] = useState<TaskSession | null>(null)
  const [copied, setCopied] = useState(false)
  const start = useMutation({
    mutationFn: () => api.startTaskSession(task.id),
    onSuccess: async (s) => {
      setSession(s)
      try {
        await navigator.clipboard.writeText(s.token)
        setCopied(true)
      } catch {
        setCopied(false)
      }
    },
  })
  if (!session) {
    return (
      <div className="cj-msgcard-actions">
        <button type="button" className="cj-btn is-small is-ink" disabled={start.isPending} onClick={() => start.mutate()}>
          Start task session
        </button>
        {start.isError && <span className="cj-meta">could not start: {(start.error as Error).message}</span>}
      </div>
    )
  }
  return (
    <div className="cj-msgcard-session">
      <div className="cj-msgcard-line">
        <span className="cj-caps">In a terminal</span>
      </div>
      <pre className="cj-msgcard-cmd">python backend/scripts/task_session.py {task.id} /path/to/your/clone</pre>
      <div className="cj-msgcard-line">
        {copied ? 'The task token is copied: paste it when the script asks.' : 'Copy the task token and paste it when the script asks.'}
        {!copied && (
          <button type="button" className="cj-btn is-small" onClick={() => void navigator.clipboard.writeText(session.token).then(() => setCopied(true))}>
            Copy token
          </button>
        )}
      </div>
      <div className="cj-meta">It is shown once and never stored in a file. Edits are allowed on the task&apos;s files only.</div>
    </div>
  )
}

export function TaskCardView({ card, space }: { card: TaskCard; space: number }) {
  const refresh = useRefresh(space)
  const approve = useMutation({ mutationFn: () => api.approveTask(card.id), onSettled: refresh })
  const decline = useMutation({ mutationFn: () => api.declineTask(card.id), onSettled: refresh })
  const label = card.issue ? `#${card.issue} ` : ''
  return (
    <div className={`cj-msgcard is-task is-${card.status}`}>
      <div className="cj-msgcard-head">
        <strong>
          Task {label}
          <SafeText text={String(card.title.value ?? '')} />
        </strong>
        <span className="cj-meta">{STATUS[card.status]}</span>
      </div>
      {card.plan?.value ? (
        <div className="cj-msgcard-line">
          <span className="cj-caps">Plan</span> <SafeText text={String(card.plan.value)} />
        </div>
      ) : null}
      <div className="cj-msgcard-line">
        <span className="cj-caps">May change {card.scope.length} file{card.scope.length === 1 ? '' : 's'}</span>
      </div>
      <Files files={card.scope} />
      {card.status === 'proposed' && (
        <div className="cj-msgcard-actions">
          <button type="button" className="cj-btn is-small is-ink" disabled={approve.isPending} onClick={() => approve.mutate()}>
            Approve
          </button>
          <button type="button" className="cj-btn is-small" disabled={decline.isPending} onClick={() => decline.mutate()}>
            Decline
          </button>
        </div>
      )}
      {(card.status === 'approved' || card.status === 'running') && <Session task={card} />}
    </div>
  )
}

export function ScopeCardView({ card, space }: { card: ScopeCard; space: number }) {
  const refresh = useRefresh(space)
  const approve = useMutation({ mutationFn: () => api.approveScope(card.id), onSettled: refresh })
  const decline = useMutation({ mutationFn: () => api.declineScope(card.id), onSettled: refresh })
  return (
    <div className={`cj-msgcard is-scope${card.status === 'pending' ? ' is-needs' : ''}`}>
      <div className="cj-msgcard-head">
        <strong>Edit outside the task</strong>
        <span className="cj-meta">{card.status === 'pending' ? 'waiting for you' : card.status}</span>
      </div>
      <Files files={card.files} />
      {card.reason?.value ? (
        <div className="cj-msgcard-line">
          <span className="cj-caps">Why</span> <SafeText text={String(card.reason.value)} />
        </div>
      ) : null}
      {card.status === 'pending' && (
        <div className="cj-msgcard-actions">
          <button type="button" className="cj-btn is-small is-ink" disabled={approve.isPending} onClick={() => approve.mutate()}>
            Approve
          </button>
          <button type="button" className="cj-btn is-small" disabled={decline.isPending} onClick={() => decline.mutate()}>
            Decline
          </button>
          <span className="cj-meta">Claude Code also asks in its terminal before the edit.</span>
        </div>
      )}
    </div>
  )
}

export function HandoffCardView({ card }: { card: HandoffCard }) {
  const branch = card.branch?.value ? String(card.branch.value) : `fix-${card.issue ?? card.task}`
  return (
    <div className={`cj-msgcard is-handoff${card.outside.length ? ' is-needs' : ''}`}>
      <div className="cj-msgcard-head">
        <strong>Ready for your review</strong>
        <span className="cj-meta">
          {card.files.length} file{card.files.length === 1 ? '' : 's'} changed
          {card.outside.length ? ` · ${card.outside.length} outside the task` : ''}
        </span>
      </div>
      <Files files={card.files} flagged={card.outside} />
      <div className="cj-msgcard-line">
        <span className="cj-caps">You run</span>
      </div>
      <pre className="cj-msgcard-cmd">
        {`git diff\ngit switch -c ${branch}\ngit commit -am "…"\ngit push -u origin ${branch}\ngh pr create`}
      </pre>
      <div className="cj-meta">Claude Code never pushes or opens the PR. Review the diff before you commit.</div>
    </div>
  )
}
