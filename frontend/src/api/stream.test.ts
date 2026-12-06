import { describe, expect, it, vi } from 'vitest'
import { openStream } from './stream'

function body(chunks: string[]) {
  return new ReadableStream({
    start(c) {
      for (const ch of chunks) c.enqueue(new TextEncoder().encode(ch))
      c.close()
    },
  })
}

const frame = (id: number) => `id: ${id}\nevent: event\ndata: ${JSON.stringify({ id, operations: [], status: 'applied', actor: 'user:1' })}\n\n`

describe('the event stream', () => {
  it('delivers events and presence, then resumes after the last id with backoff', async () => {
    const urls: string[] = []
    let call = 0
    const fetchImpl = vi.fn(async (url: string) => {
      urls.push(url)
      call += 1
      if (call === 1)
        return new Response(body([': open\n\n', frame(5).slice(0, 20), frame(5).slice(20), 'event: presence\ndata: {"connected":true}\n\n']))
      if (call === 2) throw new TypeError('dropped')
      return new Response(body([frame(6), frame(5)]))
    })
    const events: number[] = []
    const presence: boolean[] = []
    const opens: boolean[] = []
    const stop = openStream(
      3,
      4,
      { onEvent: (e) => events.push(e.id), onPresence: (p) => presence.push(p.connected), onOpen: (o) => opens.push(o) },
      { fetchImpl: fetchImpl as unknown as typeof fetch, backoff: [1] },
    )
    await vi.waitFor(() => expect(events).toEqual([5, 6]))
    stop()
    expect(presence).toEqual([true])
    expect(urls[0]).toBe('/api/spaces/3/stream?after=4')
    expect(urls[1]).toBe('/api/spaces/3/stream?after=5')
    expect(urls[2]).toBe('/api/spaces/3/stream?after=5')
    expect(opens).toContain(false)
  })
})
