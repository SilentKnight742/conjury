/**
 * A node's chat: your messages go to the connected agent (it hears them
 * through wait_for_user) and its replies come back through post_message.
 * With no agent connected the message area becomes a dashed panel and the
 * input stays visible but disabled.
 */
import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { Message } from '../api/types'
import { chatEntries } from './entries'
import { ChatIcon } from '../ui/bits'
import { SafeText } from '../ui/SafeText'

export function ChatMessages({ messages }: { messages: Message[] }) {
  return (
    <div className="chat-log" role="log" aria-live="polite">
      {chatEntries(messages).map((e) =>
        e.kind === 'acts' ? (
          <div key={e.id} className="acts">
            {e.lines.map((l, i) => (
              <span key={i} className="act">
                <span className="act-done">✓ </span>
                <SafeText text={l} />
              </span>
            ))}
          </div>
        ) : (
          <div key={e.id} className={`bubble bubble-${e.kind}`}>
            <SafeText text={e.text} />
          </div>
        ),
      )}
    </div>
  )
}

export function Chat({
  space,
  node,
  title,
  connected,
  scope,
  head = true,
}: {
  space: number
  node: number
  title: string
  connected: boolean
  scope: string
  /** false inside a window whose header already says it. */
  head?: boolean
}) {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const messages = useQuery({ queryKey: ['messages', space, node], queryFn: () => api.messages(node) })
  const send = useMutation({
    mutationFn: (t: string) => api.send(node, t),
    onSuccess: () => {
      setText('')
      void messages.refetch()
    },
  })
  const submit = () => {
    if (!connected || !text.trim() || send.isPending) return
    send.mutate(text.trim())
  }
  return (
    <div className="chat">
      {head && <div className="chat-head">
        <ChatIcon />
        <span className="chat-title">Chat</span>· {scope}
      </div>}
      {connected ? (
        <ChatMessages messages={messages.data ?? []} />
      ) : (
        <div className="chat-offline">
          <div className="dashed-panel">
            <span className="ring-hollow" aria-hidden="true" />
            <strong>No agent connected</strong>
            <span>Connect Claude Code to chat. Everything already written in this node still works without it.</span>
            <button type="button" className="btn btn-primary" onClick={() => navigate(`/spaces/${space}/connect`)}>
              Connect Claude Code
            </button>
          </div>
        </div>
      )}
      {send.error && <p className="error-line" role="alert">{describeError(send.error)}</p>}
      <form
        className="chat-input"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <label className="grow">
          <span className="sr-only">Message {title}</span>
          <input
            type="text"
            value={text}
            placeholder={connected ? `Ask about ${title}…` : 'Connect an agent to chat'}
            aria-disabled={!connected}
            readOnly={!connected}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <button type="submit" className="send" aria-label="Send" aria-disabled={!connected || !text.trim()}>
          ↑
        </button>
      </form>
    </div>
  )
}
