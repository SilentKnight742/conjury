import { describe, expect, it, vi } from 'vitest'
import { Refusal, makeClient } from './client'
import { ApiError, describeError } from './errors'

function respond(status: number, body: unknown) {
  return vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))
}

describe('the API client', () => {
  it('sends the visitor header and JSON bodies', async () => {
    const f = respond(200, { ok: true })
    await makeClient(f as unknown as typeof fetch).answer(4, 'Yes')
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/questions/4/answer')
    expect((init.headers as Record<string, string>)['X-Conjury-Visitor']).toMatch(/.{16,}/)
    expect(JSON.parse(init.body as string)).toEqual({ answer: 'Yes' })
  })

  it('maps refusals to Refusal with the code and event id', async () => {
    const f = respond(422, { detail: 'not in the outline you approved', code: 'outline.approved_only', event_id: 9 })
    const err = await makeClient(f as unknown as typeof fetch).setCell(1, 'done', true).catch((e) => e)
    expect(err).toBeInstanceOf(Refusal)
    expect([err.code, err.eventId, err.status]).toEqual(['outline.approved_only', 9, 422])
  })

  it('maps the offline chat and plain errors', async () => {
    const offline = await makeClient(respond(409, { detail: 'No agent connected.', code: 'agent.offline' }) as unknown as typeof fetch)
      .send(1, 'hi')
      .catch((e: Refusal) => e)
    expect((offline as Refusal).code).toBe('agent.offline')
    const plain = await makeClient(respond(404, { detail: 'Not found.' }) as unknown as typeof fetch).status(1).catch((e) => e)
    expect(plain).toBeInstanceOf(ApiError)
    expect(plain).not.toBeInstanceOf(Refusal)
    expect(describeError(plain)).toBe('Not found.')
    expect(describeError(new TypeError('x'))).toBe('Cannot reach the Conjury server.')
  })
})
