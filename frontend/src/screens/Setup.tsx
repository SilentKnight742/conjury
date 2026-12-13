/**
 * How a space starts: the brief, connecting the agent (01), its questions
 * (02) and the outline to approve (03). A connection needs a space, so the
 * space is created from the brief first; then the agent is connected and
 * starts on its own.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { NewConnection, Outline, OutlineItem, Question, SpaceStatus } from '../api/types'
import { canonicalRepo, connectionState, fromLine, seenAgo } from '../lib/format'
import { Check, CloseIcon, LockIcon } from '../ui/bits'
import { SafeText } from '../ui/SafeText'

function Copyable({ label, text, masked = false }: { label: string; text: string; masked?: boolean }) {
  const [copied, setCopied] = useState(false)
  // A secret stays masked on screen (screenshots, screen shares); Copy still
  // copies it whole.
  const shown = masked ? `${'•'.repeat(12)}${text.slice(-4)}` : text
  return (
    <div className="copy-row">
      <code className="copy-field" aria-label={label}>
        {shown}
      </code>
      <button
        type="button"
        className="btn"
        onClick={() => {
          void navigator.clipboard?.writeText(text)
          setCopied(true)
          setTimeout(() => setCopied(false), 1600)
        }}
      >
        {copied ? 'Copied' : 'Copy'}
      </button>
    </div>
  )
}

export function MayDo() {
  return (
    <div className="may-do">
      <strong>What the agent may do here</strong>
      <span><Check /> Read the repo and propose an outline</span>
      <span><Check /> Write only the nodes you approve</span>
      <span className="no"><CloseIcon /> Delete anything, or write outside the outline</span>
      <span className="no"><CloseIcon /> Comment, push or open a PR without asking you first</span>
    </div>
  )
}

/** 01, right: connect an agent. The token is shown once, right after the connection is made. */
export function ConnectCard({ space, status, fresh }: { space: number; status: SpaceStatus; fresh: NewConnection | null }) {
  const qc = useQueryClient()
  const [made, setMade] = useState<NewConnection | null>(fresh)
  const connect = useMutation({
    mutationFn: () => api.connect(space),
    onSuccess: (c) => {
      setMade(c)
      void qc.invalidateQueries({ queryKey: ['status', space] })
    },
  })
  return (
    <section className="panel connect-card" aria-label="Connect an agent">
      <h2>{status.outline.approved ? 'Reconnect Claude Code' : 'Connect an agent'}</h2>
      <p className="muted">Conjury does no thinking of its own. Your agent reads, proposes and writes; Conjury checks every write.</p>
      {made ? (
        <>
          <h3><span className="step-n">1</span> This space's MCP address</h3>
          <Copyable label="MCP address" text={made.url} />
          <h3><span className="step-n">2</span> Copy the token</h3>
          <Copyable label="Token" text={made.token} masked />
          <h3><span className="step-n">3</span> Start Claude Code, from the Conjury folder</h3>
          <Copyable label="Claude Code command" text={made.command} />
          <p className="hint">
            Shown once. Paste the token when the command asks: it stays in that shell, never in a file. Export GITHUB_TOKEN
            first (a read-only token; docs/run.md). Remove the connection here when you are done and the token stops working.
          </p>
          <h3><span className="step-n">4</span> When /mcp shows conjury and github connected, type</h3>
          <Copyable label="Start mapping" text={made.start} />
        </>
      ) : (
        <div className="no-token">
          <p className="muted">
            {status.connections
              ? 'This space has a connection. Its token was shown once, when it was made; Claude Code still has it.'
              : 'Make a connection for this space: you get an address and a command for Claude Code.'}
          </p>
          <button type="button" className="btn btn-primary" onClick={() => connect.mutate()} disabled={connect.isPending}>
            {status.connections ? 'New connection' : 'Create a connection'}
          </button>
          {connect.error && <p className="error-line" role="alert">{describeError(connect.error)}</p>}
        </div>
      )}
      <h3><span className="step-n">{made ? 5 : '·'}</span> Status</h3>
      <StatusBar status={status} />
      <Connections space={space} />
      <MayDo />
    </section>
  )
}

/** The status line under the connect steps: the real presence. */
function StatusBar({ status }: { status: SpaceStatus }) {
  const a = status.agent
  if (a.connected)
    return (
      <div className="status-bar is-connected" role="status">
        <span className="dot" aria-hidden="true" /> Claude Code connected · session {String(a.connection ?? '').padStart(4, '0')}
      </div>
    )
  if (a.paused)
    return (
      <div className="status-bar is-waiting" role="status">
        <span className="ring-pulse" aria-hidden="true" /> Claude Code paused{a.last_seen ? `, last seen ${seenAgo(a.last_seen, status.now)}` : ''}. Type{' '}
        {a.resume ?? '/mcp__conjury__map'} in its terminal to resume.
      </div>
    )
  if (a.last_seen)
    return (
      <div className="status-bar is-waiting" role="status">
        <span className="ring-pulse" aria-hidden="true" /> Session ended, last seen {seenAgo(a.last_seen, status.now)}. Start Claude Code again with a
        connection's token, then type /mcp__conjury__map.
      </div>
    )
  return (
    <div className="status-bar is-waiting" role="status">
      <span className="ring-pulse" aria-hidden="true" /> Nothing has connected yet. Run the command, then type the start command in Claude Code.
    </div>
  )
}

/** Undesigned: this space's connections, each removable (its token stops working). */
function Connections({ space }: { space: number }) {
  const qc = useQueryClient()
  // Presence changes without events (a session waiting, then gone quiet):
  // refetch on a timer as well as on every event.
  const list = useQuery({ queryKey: ['connections', space], queryFn: () => api.connections(space), refetchInterval: 15_000 })
  const remove = useMutation({
    mutationFn: api.disconnect,
    onSettled: () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === space }),
  })
  const live = (list.data ?? []).filter((c) => !c.revoked)
  if (!live.length) return null
  return (
    <div className="connections">
      <h3>Connections</h3>
      <ul>
        {live.map((c) => (
          <li key={c.id}>
            <span className={`dot${c.connected ? '' : ' is-off'}`} aria-hidden="true" />
            <span className="grow">
              {c.label} · <span className="mono">{c.actor}</span> ·{' '}
              <span className="muted">{connectionState(c)}</span>
            </span>
            <button type="button" className="btn" onClick={() => remove.mutate(c.id)} disabled={remove.isPending}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      {remove.error && <p className="error-line" role="alert">{describeError(remove.error)}</p>}
    </div>
  )
}

/** 01, left, after the space exists: the brief, read-only. */
export function BriefCard({ status }: { status: SpaceStatus }) {
  const repo = status.brief.repo?.replace(/^https?:\/\//, '')
  return (
    <section className="panel brief-card" aria-label="Your brief">
      <h1>What do you want to do?</h1>
      <p className="muted">The agent builds the space around this, and nothing else.</p>
      <h3>Your brief</h3>
      <blockquote className="brief-text">
        <SafeText text={status.brief.text} />
      </blockquote>
      {repo && (
        <>
          <h3>Repository</h3>
          <div className="repo-field mono">
            {repo}
            <span className="tag">public · read-only</span>
          </div>
          <p className="hint">Conjury only reads it. Comments, pushes and PRs are yours to make.</p>
        </>
      )}
      <div className="brief-foot">
        {status.agent.connected ? (
          <span className="muted">
            <span className="dot" aria-hidden="true" /> Claude Code has your brief. It asks at most three questions, then proposes an outline.
          </span>
        ) : (
          <span className="muted">Connect an agent (on the right). Your brief is kept; the agent starts as soon as it connects.</span>
        )}
      </div>
    </section>
  )
}

/** Reconnecting to a built space: what is there, and that nothing is rebuilt. */
export function SpaceSummaryCard({ status }: { status: SpaceStatus }) {
  const repo = status.brief.repo?.replace(/^https?:\/\/(github\.com\/)?/, '')
  const a = status.agent
  const seen = a.connected ? 'connected now' : a.last_seen ? seenAgo(a.last_seen, status.now) : 'never'
  return (
    <section className="panel brief-card" aria-label="This space">
      <h1>Reconnect Claude Code</h1>
      <p className="muted">It picks up where it left off; nothing is rebuilt.</p>
      <h3>Your brief</h3>
      <blockquote className="brief-text">
        <SafeText text={status.brief.text} />
      </blockquote>
      {repo && (
        <>
          <h3>Repository</h3>
          <div className="repo-field mono">
            {repo}
            <span className="tag">public · read-only</span>
          </div>
        </>
      )}
      <h3>The space</h3>
      <dl className="space-facts">
        <div>
          <dt>Nodes</dt>
          <dd>{status.outline.built} built of {status.outline.nodes} approved</dd>
        </div>
        <div>
          <dt>Records</dt>
          <dd>{status.counts.records}</dd>
        </div>
        <div>
          <dt>Agent last seen</dt>
          <dd>{seen}</dd>
        </div>
      </dl>
    </section>
  )
}

/** 01 before the space exists: write the brief, then create the space. */
export function NewBriefForm() {
  const navigate = useNavigate()
  const [brief, setBrief] = useState('')
  const [repo, setRepo] = useState('')
  const repoUrl = repo.trim() ? canonicalRepo(repo) : null
  const repoBad = !!repo.trim() && repoUrl === null
  const create = useMutation({
    mutationFn: async () => {
      const url = repo.trim() ? canonicalRepo(repo) : null
      const name = url ? url.split('/').pop()! : 'My space'
      const made = await api.createSpace(name, brief.trim(), url)
      const conn = await api.connect(made.space.id)
      return { space: made.space.id, conn }
    },
    onSuccess: ({ space, conn }) => navigate(`/spaces/${space}`, { state: { connection: conn } }),
  })
  return (
    <section className="panel brief-card" aria-label="Your brief">
      <h1>What do you want to do?</h1>
      <p className="muted">Say it the way you'd tell a friend. The agent builds the space around this, and nothing else.</p>
      <label className="field">
        <span>Your brief</span>
        <textarea rows={6} value={brief} maxLength={4000} onChange={(e) => setBrief(e.target.value)} />
      </label>
      <p className="helps">
        Helps to say: <span className="chip">what you know</span> <span className="chip">what you want to finish</span>{' '}
        <span className="chip">how much time you have</span>
      </p>
      <label className="field">
        <span>Repository</span>
        <input type="text" className="mono" placeholder="owner/repo" value={repo} onChange={(e) => setRepo(e.target.value)} />
      </label>
      {repoBad ? (
        <p className="error-line" role="alert">
          Not a GitHub repository. Use owner/name, github.com/owner/name or its URL.
        </p>
      ) : (
        <p className="hint">
          {repoUrl ? <span className="mono">{repoUrl.replace('https://', '')}</span> : 'owner/name or a GitHub URL'} · Conjury only reads it.
          Comments, pushes and PRs are yours to make.
        </p>
      )}
      <div className="brief-foot">
        <button
          type="button"
          className="btn btn-primary btn-lg"
          aria-disabled={!brief.trim() || repoBad || create.isPending}
          onClick={() => brief.trim() && !repoBad && !create.isPending && create.mutate()}
        >
          Create the space
        </button>
        <span className="muted">Next, connect Claude Code to it.</span>
      </div>
      {create.error && <p className="error-line" role="alert">{describeError(create.error)}</p>}
    </section>
  )
}

/** 02: the agent's questions, as radio choices. */
export function Questions({ space, questions, status }: { space: number; questions: Question[]; status: SpaceStatus }) {
  const qc = useQueryClient()
  const [picked, setPicked] = useState<Record<number, string>>({})
  const [extra, setExtra] = useState('')
  const open = questions.filter((q) => !q.answer)
  const left = open.filter((q) => !picked[q.id]).length
  const send = useMutation({
    mutationFn: async () => {
      for (const q of open) if (picked[q.id]) await api.answer(q.id, picked[q.id])
      if (extra.trim() && status.agent.connected) await api.send(space, extra.trim())
    },
    onSettled: () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === space }),
  })
  const sent = open.length === 0
  return (
    <section className="panel questions" aria-label="Questions">
      <header className="panel-head">
        <span className="avatar avatar-agent" aria-hidden="true">CC</span>
        <h1>
          Claude Code has {questions.length} question{questions.length === 1 ? '' : 's'} before it proposes a space
        </h1>
      </header>
      <blockquote className="brief-quote">
        <span className="faint">Your brief</span>“<SafeText text={status.brief.text} />”
      </blockquote>
      <p className="read-line"><span className="dot" aria-hidden="true" /> Nothing written yet: so far the agent has only read the repo and asked.</p>
      {questions.map((q, i) => (
        <fieldset key={q.id} className="question">
          <legend>
            <span className="mono faint">{i + 1}/{questions.length}</span> {q.text}
          </legend>
          {q.why && <p className="why">Why it asks: <SafeText text={q.why} /></p>}
          <div role="radiogroup" aria-label={q.text} className="choices">
            {q.choices.map((c) => {
              const chosen = (q.answer?.value ?? picked[q.id]) === c
              return (
                <button
                  key={c}
                  type="button"
                  role="radio"
                  aria-checked={chosen}
                  aria-disabled={!!q.answer}
                  className={`choice${chosen ? ' is-on' : ''}`}
                  onClick={() => !q.answer && setPicked((p) => ({ ...p, [q.id]: c }))}
                >
                  <span className="radio" aria-hidden="true" />
                  {c}
                </button>
              )
            })}
            {!q.choices.length && (
              <input
                type="text"
                aria-label={`Answer: ${q.text}`}
                value={String(q.answer?.value ?? picked[q.id] ?? '')}
                readOnly={!!q.answer}
                onChange={(e) => setPicked((p) => ({ ...p, [q.id]: e.target.value }))}
              />
            )}
          </div>
        </fieldset>
      ))}
      <p className="muted small">It doesn't ask what it can read for itself. Toolchain, test command and contribution rules come from the repo.</p>
      {sent ? (
        <div className="status-bar is-dark" role="status">
          <span className="ring-pulse light" aria-hidden="true" /> Drafting an outline… Still nothing written.
        </div>
      ) : (
        <div className="question-foot">
          <input type="text" placeholder="Anything else it should know? (optional)" value={extra} onChange={(e) => setExtra(e.target.value)} />
          <button
            type="button"
            className="btn btn-primary btn-lg"
            aria-disabled={left > 0 || send.isPending}
            onClick={() => left === 0 && !send.isPending && send.mutate()}
          >
            {left > 0 ? `${left} left to answer` : 'Send answers'}
          </button>
        </div>
      )}
      {send.error && <p className="error-line" role="alert">{describeError(send.error)}</p>}
    </section>
  )
}

function OutlineRow({
  item,
  removed,
  note,
  onRemove,
  onNote,
  editing,
  setEditing,
}: {
  item: OutlineItem
  removed: boolean
  note: string
  onRemove: () => void
  onNote: (n: string) => void
  editing: boolean
  setEditing: (b: boolean) => void
}) {
  return (
    <li className={`outline-row${removed ? ' is-removed' : ''}${item.root ? ' is-root' : ''}`}>
      <span className={`outline-mark${item.deferred ? ' is-deferred' : ''}${item.root ? ' is-root' : ''}`} aria-hidden="true" />
      <div className="outline-text">
        <span className="outline-title">
          {removed ? <s>{item.title}</s> : item.title}
          {item.deferred && <span className="tag dashed">created when you pick one</span>}
        </span>
        <span className="why">
          <span className="faint">Why: </span>
          <SafeText text={item.reason} />
        </span>
        {(item.contents || item.sources.length > 0) && (
          <span className="contents">{[item.contents, fromLine(item.sources)].filter(Boolean).join(' · ')}</span>
        )}
        {editing ? (
          <input
            className="note-edit"
            autoFocus
            aria-label={`Note on ${item.title}`}
            value={note}
            maxLength={1000}
            onChange={(e) => onNote(e.target.value)}
            onBlur={() => setEditing(false)}
            onKeyDown={(e) => e.key === 'Enter' && setEditing(false)}
          />
        ) : (
          note && <span className="your-note">Your note: {note}</span>
        )}
      </div>
      <div className="row-actions">
        {!removed && (
          <button type="button" className="btn" onClick={() => setEditing(true)}>
            {note ? 'Edit note' : 'Add a note'}
          </button>
        )}
        {!item.root && (
          <button type="button" className="btn" onClick={onRemove}>
            {removed ? 'Restore' : 'Remove'}
          </button>
        )}
      </div>
    </li>
  )
}

/** 03: the outline to approve (remove rows, add notes), and its layout as dashed cards. */
export function OutlineReview({ space, outline, status, questions }: { space: number; outline: Outline; status: SpaceStatus; questions: Question[] }) {
  const qc = useQueryClient()
  const [removed, setRemoved] = useState<Set<number>>(new Set())
  const [notes, setNotes] = useState<Record<number, string>>({})
  const [editing, setEditing] = useState<number | null>(null)
  const [ask, setAsk] = useState('')
  const refresh = () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === space })
  const approve = useMutation({
    mutationFn: () =>
      api.approve(
        outline.id,
        [...removed],
        Object.fromEntries(Object.entries(notes).filter(([id, n]) => n.trim() && !removed.has(Number(id)))),
      ),
    onSettled: refresh,
  })
  const decline = useMutation({ mutationFn: () => api.decline(outline.id, ask.trim()), onSettled: refresh })
  const kept = outline.items.filter((i) => !removed.has(i.id) && !i.root)
  const answers = questions.filter((q) => q.answer).map((q) => `${q.text.replace(/\?$/, '')}: ${String(q.answer!.value).toLowerCase()}`)
  return (
    <div className="outline-screen">
      <section className="panel outline-panel" aria-label="The proposed outline">
        <header className="panel-head">
          <span className="avatar avatar-agent" aria-hidden="true">CC</span>
          <h1>{outline.kind === 'addition' ? 'An outline addition' : 'The space Claude Code proposes'}</h1>
          <span className="faint">{kept.length} nodes</span>
        </header>
        <blockquote className="brief-quote">
          <span className="faint">Your brief{answers.length ? ' · and your answers' : ''}</span>“<SafeText text={status.brief.text} />”
          {answers.length > 0 && <span className="faint">{answers.join(' · ')}</span>}
        </blockquote>
        <ol className="outline-rows">
          {outline.items.map((item) => (
            <OutlineRow
              key={item.id}
              item={item}
              removed={removed.has(item.id)}
              note={notes[item.id] ?? ''}
              onRemove={() =>
                setRemoved((s) => {
                  const n = new Set(s)
                  if (n.has(item.id)) n.delete(item.id)
                  else n.add(item.id)
                  return n
                })
              }
              onNote={(t) => setNotes((n) => ({ ...n, [item.id]: t }))}
              editing={editing === item.id}
              setEditing={(b) => setEditing(b ? item.id : null)}
            />
          ))}
        </ol>
        {outline.left_out.length > 0 && (
          <div className="left-out">
            <strong>Left out, because your brief doesn't ask for them:</strong> {outline.left_out.map((l) => l.title).join(', ')}
          </div>
        )}
        <div className="lock-line">
          <LockIcon /> Nothing is built until you approve. So far the agent has written nothing to your nodes.
        </div>
        <div className="outline-foot">
          <input type="text" placeholder="Ask for changes, e.g. “add the docs folder”" value={ask} onChange={(e) => setAsk(e.target.value)} maxLength={1000} />
          {ask.trim() ? (
            <button type="button" className="btn btn-lg" onClick={() => decline.mutate()} disabled={decline.isPending}>
              Ask for changes
            </button>
          ) : (
            <button type="button" className="btn btn-primary btn-lg" onClick={() => approve.mutate()} disabled={approve.isPending}>
              Approve and build {kept.length} node{kept.length === 1 ? '' : 's'}
            </button>
          )}
        </div>
        {(approve.error || decline.error) && <p className="error-line" role="alert">{describeError(approve.error ?? decline.error)}</p>}
      </section>
      <section className="layout-preview" aria-label="How the space will be laid out">
        <p className="faint"><span className="outline-mark is-deferred" aria-hidden="true" /> How the space will be laid out · not built yet</p>
        <div className="layout-grid">
          {outline.items.map((item) => (
            <div key={item.id} className={`ghost-card static${removed.has(item.id) ? ' is-removed' : ''}${item.root ? ' is-root' : ''}`}>
              <span className="ghost-title">{item.title}</span>
              <span className="ghost-sub">{item.deferred ? 'After you pick one' : (item.contents ?? item.reason)}</span>
              {notes[item.id]?.trim() && !removed.has(item.id) && <span className="ghost-note">✎ note added</span>}
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
