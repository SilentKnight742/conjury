/**
 * The HTTP client for the Conjury API. Every request carries the anonymous
 * visitor token. Errors come back as ApiError; a refused batch also carries
 * its refusal code and the refused event's id.
 */
import { visitorToken } from '../lib/visitor'
import { ApiError } from './errors'
import type {
  Canvas,
  LayerCanvas,
  LayerView,
  Rails,
  Thread,
  Connection,
  DeleteRequest,
  Gap,
  EventRow,
  Message,
  NewConnection,
  NodeRow,
  Outline,
  Question,
  RecordView,
  Shape,
  SpaceStatus,
  TaskSession,
} from './types'

export { ApiError }

/** A write the kernel refused (or a desk rule): nothing changed. */
export class Refusal extends ApiError {
  code: string
  eventId: number | null
  constructor(status: number, message: string, code: string, eventId: number | null) {
    super(status, message)
    this.code = code
    this.eventId = eventId
  }
}

export type Fetch = typeof fetch

export function makeClient(fetchImpl: Fetch = (...a) => fetch(...a), base = '') {
  async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = { 'X-Conjury-Visitor': visitorToken() }
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    const res = await fetchImpl(base + path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    if (res.ok) return (await res.json()) as T
    let detail = res.statusText || `HTTP ${res.status}`
    let code: string | null = null
    let eventId: number | null = null
    try {
      const data = await res.json()
      if (typeof data?.detail === 'string') detail = data.detail
      else if (Array.isArray(data?.detail))
        detail = data.detail.map((d: { msg?: string }) => d.msg).join('; ')
      if (typeof data?.code === 'string') code = data.code
      if (typeof data?.event_id === 'number') eventId = data.event_id
    } catch {
      // not JSON
    }
    if (code) throw new Refusal(res.status, detail, code, eventId)
    throw new ApiError(res.status, detail)
  }
  const get = <T,>(path: string) => request<T>('GET', path)
  const post = <T,>(path: string, body: unknown = {}) => request<T>('POST', path, body)

  return {
    request,
    spaces: () => get<NodeRow[]>('/api/spaces'),
    createSpace: (title: string, brief: string, repo: string | null) =>
      post<{ space: NodeRow }>('/api/spaces', { title, brief, repo }),
    status: (space: number) => get<SpaceStatus>(`/api/spaces/${space}/status`),
    canvas: (node: number) => get<Canvas>(`/api/nodes/${node}/canvas`),
    events: (space: number, opts: { before?: number; limit?: number; refused?: boolean } = {}) => {
      const q = new URLSearchParams()
      if (opts.before) q.set('before', String(opts.before))
      q.set('limit', String(opts.limit ?? 50))
      if (opts.refused) q.set('include_refused', 'true')
      return get<{ events: EventRow[]; next_before: number | null }>(
        `/api/spaces/${space}/events?${q}`,
      )
    },
    nodeEvents: (node: number) =>
      get<{ events: EventRow[]; next_before: number | null }>(`/api/nodes/${node}/events?descendants=true&limit=60`),
    gaps: (space: number) => get<Gap[]>(`/api/spaces/${space}/gaps`),
    deleteRequests: (space: number) => get<DeleteRequest[]>(`/api/spaces/${space}/delete-requests`),
    confirmDelete: (id: number) => post(`/api/delete-requests/${id}/confirm`),
    // working on code (tasks)
    approveTask: (id: number) => post(`/api/tasks/${id}/approve`),
    declineTask: (id: number) => post(`/api/tasks/${id}/decline`),
    startTaskSession: (id: number) => post<TaskSession>(`/api/tasks/${id}/session`),
    approveScope: (id: number) => post(`/api/scope-requests/${id}/approve`),
    declineScope: (id: number) => post(`/api/scope-requests/${id}/decline`),
    declineDelete: (id: number) => post(`/api/delete-requests/${id}/decline`),
    record: (id: number) => get<RecordView>(`/api/records/${id}`),
    history: (id: number) =>
      get<{ record: RecordView; events: EventRow[] }>(`/api/records/${id}/history`),
    setCell: (record: number, slot: string, value: unknown) =>
      request<{ record: RecordView }>('PATCH', `/api/records/${record}/cells/${slot}`, { value }),
    createRecord: (node: number, shape: string, cells: Record<string, unknown>) =>
      post<{ id: number }>(`/api/nodes/${node}/records`, { shape, cells }),
    place: (canvas: number, target: { type: string; id: number }, x: number, y: number) =>
      request<{ id: number }>('PUT', `/api/nodes/${canvas}/placements`, { target, x, y }),
    shapes: () => get<Shape[]>('/api/shapes'),
    // agents
    connect: (space: number) => post<NewConnection>(`/api/spaces/${space}/agents`),
    connections: (space: number) => get<Connection[]>(`/api/spaces/${space}/agents`),
    disconnect: (id: number) => request<Connection>('DELETE', `/api/agents/${id}`),
    // the conversation
    questions: (space: number) => get<Question[]>(`/api/spaces/${space}/questions`),
    answer: (question: number, answer: string) =>
      post(`/api/questions/${question}/answer`, { answer }),
    outlines: (space: number) => get<Outline[]>(`/api/spaces/${space}/outlines`),
    approve: (outline: number, removed: number[], notes: Record<number, string>) =>
      post(`/api/outlines/${outline}/approve`, { removed, notes }),
    decline: (outline: number, note: string | null) =>
      post(`/api/outlines/${outline}/decline`, { note }),
    // G3.5: layers, the canvas, the rails
    layer: (node: number) => get<LayerView>(`/api/nodes/${node}/layer`),
    layerCanvas: (node: number) => get<LayerCanvas>(`/api/nodes/${node}/layer/canvas`),
    rails: (node: number) => get<Rails>(`/api/nodes/${node}/layer/widgets`),
    enter: (node: number) => post<{ visit: number; first: boolean }>(`/api/nodes/${node}/enter`),
    seen: (node: number) => post<{ node: number; seen: number }>(`/api/nodes/${node}/seen`),
    moveSection: (section: number, change: { x: number; y: number } | { w: number; h: number } | { grow: true }) =>
      request<{ event: EventRow }>('PATCH', `/api/sections/${section}`, change),
    thread: (space: number) => get<Thread>(`/api/spaces/${space}/thread`),
    sendRefs: (node: number, text: string, refs: number[]) =>
      post<{ message_id: number }>(`/api/nodes/${node}/messages`, { text, refs }),
    placeWidget: (widget: number, node: number, title: string | null, value: string | null) =>
      post<{ event: EventRow }>(`/api/widgets/${widget}/place`, { node, title, value }),
    removeWidget: (widget: number) => request<{ event: EventRow }>('DELETE', `/api/widgets/${widget}`),
    keepSection: (section: number) => post<{ event: EventRow }>(`/api/sections/${section}/keep`),
    closeSection: (section: number) => request<{ event: EventRow }>('DELETE', `/api/sections/${section}`),
    search: (space: number, q: string) =>
      get<{ q: string; hits: { type: 'node' | 'record'; id: number; title: string | null; kind?: string; shape?: string; node?: number; trail: { id: number; title: string }[] }[] }>(
        `/api/spaces/${space}/search?q=${encodeURIComponent(q)}`,
      ),
    messages: (node: number) => get<Message[]>(`/api/nodes/${node}/messages`),
    send: (node: number, text: string) => post(`/api/nodes/${node}/messages`, { text }),
  }
}

export type Client = ReturnType<typeof makeClient>

export const api: Client = makeClient()
