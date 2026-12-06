/**
 * The live event stream for one space, read with fetch (EventSource cannot
 * send the visitor header). It resumes after the last event it saw, and
 * reconnects with backoff when the connection drops.
 */
import { visitorToken } from '../lib/visitor'
import { sseParser } from './sse'
import type { EventRow, Presence } from './types'

export interface StreamHandlers {
  onEvent: (event: EventRow) => void
  onPresence: (presence: Presence) => void
  /** true when the stream is up, false while it is reconnecting. */
  onOpen?: (open: boolean) => void
}

export interface StreamOptions {
  fetchImpl?: typeof fetch
  base?: string
  /** Delays between reconnects, in ms; the last one repeats. */
  backoff?: number[]
}

export function openStream(
  space: number,
  after: number,
  handlers: StreamHandlers,
  { fetchImpl = (...a) => fetch(...a), base = '', backoff = [500, 1000, 2000, 5000] }: StreamOptions = {},
): () => void {
  const abort = new AbortController()
  let cursor = after
  let attempt = 0

  async function once() {
    const res = await fetchImpl(`${base}/api/spaces/${space}/stream?after=${cursor}`, {
      headers: { 'X-Conjury-Visitor': visitorToken(), Accept: 'text/event-stream' },
      signal: abort.signal,
    })
    if (!res.ok || !res.body) throw new Error(`stream: HTTP ${res.status}`)
    handlers.onOpen?.(true)
    attempt = 0
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    const parser = sseParser()
    for (;;) {
      const { done, value } = await reader.read()
      const frames = done ? parser.flush() : parser.push(decoder.decode(value, { stream: true }))
      for (const f of frames) {
        if (f.event === 'event') {
          const ev = f.data as EventRow
          if (ev.id > cursor) {
            cursor = ev.id
            handlers.onEvent(ev)
          }
        } else if (f.event === 'presence') handlers.onPresence(f.data as Presence)
      }
      if (done) return
    }
  }

  void (async () => {
    while (!abort.signal.aborted) {
      try {
        await once()
      } catch {
        // dropped or refused: wait, then resume from the cursor
      }
      if (abort.signal.aborted) return
      handlers.onOpen?.(false)
      const wait = backoff[Math.min(attempt, backoff.length - 1)]
      attempt += 1
      await new Promise((r) => setTimeout(r, wait))
    }
  })()

  return () => abort.abort()
}
