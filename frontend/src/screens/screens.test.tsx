/** Component tests against a fake client: the person's side of each screen. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Canvas, Outline, Question, SpaceStatus, Widget } from '../api/types'

const fake = vi.hoisted(() => ({
  answer: vi.fn(async () => ({})),
  send: vi.fn(async () => ({})),
  approve: vi.fn(async () => ({})),
  decline: vi.fn(async () => ({})),
  setCell: vi.fn(async () => ({})),
  messages: vi.fn(async () => []),
  createRecord: vi.fn(async () => ({ id: 1 })),
  place: vi.fn(async () => ({ id: 1 })),
  deleteRequests: vi.fn(async () => [
    {
      id: 40, target_type: 'record', target_id: 9, summary: "guide item 9 'Run make test-python'", status: 'pending',
      reason: { value: 'A copy <img src=x>', mark: 'agent' }, created_event: 3,
    },
  ]),
  confirmDelete: vi.fn(async () => ({})),
  declineDelete: vi.fn(async () => ({})),
}))
vi.mock('../api/client', () => ({ api: fake }))

import { Board } from '../canvas/Board'
import { DeleteRequests } from '../canvas/Overlays'
import { Chat } from '../chat/Chat'
import { WidgetView } from '../widgets/WidgetView'
import { OutlineReview, Questions } from './Setup'

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

const status: SpaceStatus = {
  space: { id: 1, space_id: 1, parent_id: null, title: 'lumen', created_event: 1, created_at: 0 },
  brief: { text: 'My first contribution.', repo: 'https://github.com/lumen-db/lumen' },
  agent: { connected: true },
  connections: 1,
  now: 0,
  last_agent_write: null,
  questions: { open: 2, asked: 2, this_round_open: 2 },
  outline: { pending: null, approved: false, nodes: 0, built: 0, waiting: [] },
  counts: { records: 0, events: 3, gaps: 0 },
}

beforeEach(() => Object.values(fake).forEach((f) => f.mockClear()))
afterEach(cleanup)

// jsdom has no layout: a ResizeObserver that reports nothing.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as unknown as typeof ResizeObserver

describe('questions (02)', () => {
  const qs: Question[] = [
    { id: 11, text: 'Do docs-only fixes count?', why: '9 of 23 are docs.', choices: ['Yes', 'No'], free_text: false, round: 0, answer: null },
    { id: 12, text: 'How much Rust?', why: null, choices: ['None', 'A little'], free_text: false, round: 0, answer: null },
  ]

  it('needs every answer, as radio choices, then sends them', async () => {
    wrap(<Questions space={1} questions={qs} status={status} />)
    const send = screen.getByRole('button', { name: '2 left to answer' })
    expect(send.getAttribute('aria-disabled')).toBe('true')
    fireEvent.click(screen.getByRole('radio', { name: 'Yes' }))
    expect(screen.getByRole('radio', { name: 'Yes' }).getAttribute('aria-checked')).toBe('true')
    fireEvent.click(screen.getByRole('radio', { name: 'A little' }))
    fireEvent.change(screen.getByPlaceholderText(/Anything else/), { target: { value: 'Mornings only.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send answers' }))
    await waitFor(() => expect(fake.answer).toHaveBeenCalledTimes(2))
    expect(fake.answer.mock.calls).toEqual([[11, 'Yes'], [12, 'A little']])
    expect(fake.send).toHaveBeenCalledWith(1, 'Mornings only.')
  })
})

describe('outline (03)', () => {
  const item = (id: number, title: string, extra: object = {}) => ({
    id, position: id, title, root: false, parent_node: null, parent_item: null, reason: 'r', contents: null,
    sources: [], deferred: false, status: 'proposed' as const, note: null, node: null, ...extra,
  })
  const outline: Outline = {
    id: 7, created_event: 3, kind: 'initial', status: 'proposed', note: null,
    left_out: [{ title: 'Storage engine', reason: 'not asked' }],
    items: [item(1, 'lumen', { root: true }), item(2, 'Getting started'), item(3, 'Candidate issues')],
  }

  it('removes, restores and notes rows, then approves exactly that', async () => {
    wrap(<OutlineReview space={1} outline={outline} status={status} questions={[]} />)
    expect(screen.getByRole('button', { name: 'Approve and build 2 nodes' })).toBeTruthy()
    const removes = screen.getAllByRole('button', { name: 'Remove' })
    fireEvent.click(removes[1]) // Candidate issues
    expect(screen.getByRole('button', { name: 'Approve and build 1 node' })).toBeTruthy()
    fireEvent.click(screen.getAllByRole('button', { name: 'Add a note' })[1]) // Getting started
    fireEvent.change(screen.getByLabelText('Note on Getting started'), { target: { value: 'Docs too' } })
    fireEvent.keyDown(screen.getByLabelText('Note on Getting started'), { key: 'Enter' })
    expect(screen.getByText('Your note: Docs too')).toBeTruthy()
    expect(screen.getByText(/Storage engine/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Approve and build 1 node' }))
    await waitFor(() => expect(fake.approve).toHaveBeenCalledWith(7, [3], { 2: 'Docs too' }))
  })

  it('asks for changes instead when there is a request', async () => {
    wrap(<OutlineReview space={1} outline={outline} status={status} questions={[]} />)
    fireEvent.change(screen.getByPlaceholderText(/Ask for changes/), { target: { value: 'add the docs folder' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask for changes' }))
    await waitFor(() => expect(fake.decline).toHaveBeenCalledWith(7, 'add the docs folder'))
  })
})

describe('chat', () => {
  it('without an agent: a dashed panel and a disabled input that still reads out', () => {
    wrap(<Chat space={1} node={2} title="My issue" connected={false} scope="the agent here sees this node only" />)
    expect(screen.getByText('No agent connected')).toBeTruthy()
    const input = screen.getByLabelText('Message My issue')
    expect(input.getAttribute('aria-disabled')).toBe('true')
    fireEvent.change(input, { target: { value: 'hi' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(fake.send).not.toHaveBeenCalled()
  })
})

const canvas: Canvas = {
  node: status.space,
  path: [{ id: 1, title: 'lumen' }],
  lead: null,
  item: null,
  counts: [],
  signals: [],
  rollup: { act_now: 0, needs_you: 1, watch: 0, changed: 0 },
  ghosts: [{ item: 9, outline: 7, kind: 'initial', title: 'My issue', contents: null, deferred: true, state: 'approved' }],
  widgets: [],
  records: [],
  children: [
    {
      id: 2, space_id: 1, parent_id: 1, title: 'Getting started', created_event: 4, created_at: 0,
      placement: { id: 1, canvas_id: 1, target: { type: 'node', id: 2 }, x: 20, y: 300, w: 300, h: 96, layer: 0, section: null },
      signals: [{ rule: 'r', severity: 'needs_you', label: '@tkade replied on #431', detail: '2 h ago', quote: 'A test would be great.', record: 5, tainted: true, sources: ['github:lumen-db/lumen#431'] }],
      signal_count: 1,
      counts: [{ shape: 'contrib.plan_step', n: 7, done: 0, one: 'plan step', many: 'plan steps' }],
      lead: 'How to build and test.',
      item: 8,
    },
  ],
}

describe('the canvas (05, 06)', () => {
  const board = (props: Partial<Parameters<typeof Board>[0]> = {}) => (
    <Board
      space={1}
      canvas={canvas}
      connected
      building={false}
      fresh={new Set()}
      writing={new Set()}
      ticked={new Set()}
      onEnter={() => {}}
      onOpenRecord={() => {}}
      {...props}
    />
  )

  it('shows attention on the card, and dashed cards for what is not built', () => {
    wrap(board())
    expect(screen.getByRole('button', { name: /Getting started: @tkade replied on #431/ })).toBeTruthy()
    expect(screen.getByText('Waits for your pick · not built yet')).toBeTruthy()
  })

  it('grows the card into its preview in place; Escape or a click outside closes it', async () => {
    const onEnter = vi.fn()
    const { container } = wrap(board({ onEnter }))
    fireEvent.click(screen.getByRole('button', { name: /Getting started:/ }))
    const card = container.querySelector('.node-card')!
    expect(card.classList.contains('is-open')).toBe(true)
    expect(screen.getByText('“', { exact: false })).toBeTruthy()
    expect(screen.getByText('0 of 7')).toBeTruthy()
    expect(screen.getByText('· the agent here sees this node only', { exact: false })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Open' }))
    expect(onEnter).toHaveBeenCalledWith(2)
    act(() => {
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    })
    expect(card.classList.contains('is-open')).toBe(false)
    fireEvent.click(screen.getByRole('button', { name: /Getting started:/ }))
    fireEvent.click(screen.getAllByRole('button', { name: 'Close preview' })[0])
    expect(card.classList.contains('is-open')).toBe(false)
  })

  it('moves a card one dot with the arrow keys, and saves it', async () => {
    wrap(board())
    fireEvent.keyDown(screen.getByRole('button', { name: /Getting started:/ }), { key: 'ArrowRight' })
    await waitFor(() => expect(fake.place).toHaveBeenCalledWith(1, { type: 'node', id: 2 }, 40, 300))
  })
})

describe('plan checklist (07)', () => {
  it('ticks a step as you, through the cell', async () => {
    const widget: Widget = {
      id: 3, node_id: 2, view: 'checklist', title: 'Plan', binding: { records: [5] }, config: { main: 'title', done: 'done' }, placement: null,
      records: [
        {
          id: 5, space_id: 1, node_id: 2, shape: 'contrib.plan_step', shape_ref: 'contrib.plan_step@1', created_event: 1, links: [],
          cells: [
            { slot: 'title', kind: 'text', value: 'Claim it', source: null, tainted: false, mark: null, event_id: 1, updated_at: 0 },
            { slot: 'done', kind: 'boolean', value: false, source: null, tainted: false, mark: null, event_id: 1, updated_at: 0 },
          ],
        },
      ],
    }
    wrap(<WidgetView widget={widget} space={1} fresh={new Set()} ticked={new Set()} onOpenRecord={() => {}} />)
    const box = screen.getByRole('checkbox', { name: 'Claim it' })
    expect(box.getAttribute('aria-checked')).toBe('false')
    expect(screen.getByText('0 of 1')).toBeTruthy()
    fireEvent.click(box)
    await waitFor(() => expect(fake.setCell).toHaveBeenCalledWith(5, 'done', true))
  })
})

describe('delete requests (undesigned)', () => {
  it('lists what the agent asked to delete; only you confirm or keep it', async () => {
    const { container } = wrap(<DeleteRequests space={1} />)
    expect(await screen.findByText("guide item 9 'Run make test-python'")).toBeTruthy()
    expect(container.querySelector('img')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Keep it' }))
    await waitFor(() => expect(fake.declineDelete).toHaveBeenCalledWith(40, expect.anything()))
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(fake.confirmDelete).toHaveBeenCalledWith(40, expect.anything()))
  })
})
