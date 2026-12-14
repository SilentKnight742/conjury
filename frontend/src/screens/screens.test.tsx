/** Component tests against a fake client: the person's side of each screen. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Outline, Question, SpaceStatus } from '../api/types'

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
  connections: vi.fn(async () => [] as unknown[]),
  connect: vi.fn(async () => ({})),
  declineDelete: vi.fn(async () => ({})),
}))
vi.mock('../api/client', () => ({ api: fake }))

import { DeleteRequests } from '../canvas/Overlays'
import { Dock } from '../frame/Chrome'
import { ConnectCard, OutlineReview, Questions, SpaceSummaryCard } from './Setup'
import { connectHint, connectionState } from '../lib/format'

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

  it('previews each node as a title over its text, the root included', () => {
    const { container } = wrap(<OutlineReview space={1} outline={outline} status={status} questions={[]} />)
    const root = container.querySelector('.ghost-card.is-root')!
    expect(root.querySelector('.ghost-title')?.textContent).toBe('lumen')
    expect(root.querySelector('.ghost-sub')?.textContent).toBe('r')
  })

  it('asks for changes instead when there is a request', async () => {
    wrap(<OutlineReview space={1} outline={outline} status={status} questions={[]} />)
    fireEvent.change(screen.getByPlaceholderText(/Ask for changes/), { target: { value: 'add the docs folder' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask for changes' }))
    await waitFor(() => expect(fake.decline).toHaveBeenCalledWith(7, 'add the docs folder'))
  })
})

describe('the dock', () => {
  it('without an agent: a disabled box that says why, and nothing is sent', () => {
    const onSend = vi.fn(async () => undefined)
    wrap(
      <Dock layer="Python bindings" connected={false} docked={null} attached={[]} candidates={[]} threadOpen={false} switcher={null} draft="hi" onDraft={() => undefined} onSend={onSend} onThread={() => undefined} onSwitcher={() => undefined} onFocus={() => undefined} onAttach={() => undefined} onDetach={() => undefined} />,
    )
    const input = screen.getByLabelText('Message') as HTMLInputElement
    expect(input.disabled).toBe(true)
    expect(input.placeholder).toBe('Connect Claude Code to ask')
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(onSend).not.toHaveBeenCalled()
  })

  it('sends with the objects you attached, and offers @ matches', () => {
    const onSend = vi.fn(async () => undefined)
    const onAttach = vi.fn()
    wrap(
      <Dock layer="Python bindings" connected docked={null} attached={[{ id: 7, name: 'cursor.rs' }]} candidates={[{ id: 8, name: 'cursor.pyi' }]} threadOpen={false} switcher={null} draft="see @curs" onDraft={() => undefined} onSend={onSend} onThread={() => undefined} onSwitcher={() => undefined} onFocus={() => undefined} onAttach={onAttach} onDetach={() => undefined} />,
    )
    fireEvent.click(screen.getByRole('option', { name: 'cursor.pyi' }))
    expect(onAttach).toHaveBeenCalledWith(8)
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(onSend).toHaveBeenCalledWith('see @curs', [7])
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

describe('reconnecting to a built space', () => {
  const now = 1_800_000_000_000
  const built: SpaceStatus = {
    ...status,
    agent: { connected: false, last_seen: now - 5 * 60_000 },
    now,
    outline: { pending: null, approved: true, nodes: 5, built: 5, waiting: [] },
    counts: { records: 42, events: 120, gaps: 0 },
  }

  it('says nothing is rebuilt, sums the space up, and shows the real state', () => {
    wrap(
      <>
        <SpaceSummaryCard status={built} />
        <ConnectCard space={1} status={built} fresh={null} />
      </>,
    )
    expect(screen.getByText('Reconnect Claude Code', { selector: 'h1' })).toBeTruthy()
    expect(screen.getByText(/nothing is rebuilt/)).toBeTruthy()
    expect(screen.getByText('5 built of 5 approved')).toBeTruthy()
    expect(screen.getByText('42')).toBeTruthy()
    expect(screen.getAllByText('5 min ago').length).toBeGreaterThan(0)
    expect(screen.getByRole('status').textContent).toMatch(/Session ended, last seen 5 min ago/)
    // None of the new-space wording.
    expect(screen.queryByText(/What do you want to do/)).toBeNull()
    expect(screen.queryByText(/at most three questions/)).toBeNull()
    expect(screen.queryByText(/Nothing has connected yet/)).toBeNull()
  })

  it('says what the connect card can do, by the real state', () => {
    const at = (agent: SpaceStatus['agent']) => connectHint({ agent, connections: 1 })
    expect(at({ connected: true, connection: 7 })).toMatch(/connected now \(session 0007\); nothing to do here/)
    expect(at({ connected: false, paused: true, resume: '/mcp__conjury__map' })).toMatch(/paused .* type \/mcp__conjury__map/)
    const ended = at({ connected: false, last_seen: now - 60_000 })
    expect(ended).toMatch(/ended\. Its token still works if you kept it/)
    expect(ended).toMatch(/otherwise make a new connection/)
    expect(ended).not.toMatch(/Claude Code still has it/)
    expect(at({ connected: false })).toMatch(/nothing has used yet/)
    expect(connectHint({ agent: { connected: false }, connections: 0 })).toMatch(/^Make a connection/)
    // On the reconnect screen of an ended session, the card says so.
    wrap(<ConnectCard space={1} status={built} fresh={null} />)
    expect(screen.getByText(/Its token still works if you kept it/)).toBeTruthy()
  })

  it('labels each connection by its real state', () => {
    const c = { id: 1, space_id: 1, actor: 'agent:1', label: 'Claude Code', created_at: 0, revoked: false }
    expect(connectionState({ ...c, connected: true, last_seen: now - 12_000 }, now)).toBe('connected · seen 12 s ago')
    expect(connectionState({ ...c, connected: false, paused: true, last_seen: now - 120_000 }, now)).toBe('paused · last seen 2 min ago')
    expect(connectionState({ ...c, connected: false, last_seen: now - 3 * 3600_000 }, now)).toBe('ended · last seen 3 h ago')
    expect(connectionState({ ...c, connected: false, last_seen: null }, now)).toBe('never connected')
  })
})

describe('connecting', () => {
  it('masks the token on screen; Copy copies it whole', async () => {
    const writeText = vi.fn(async () => undefined)
    Object.assign(navigator, { clipboard: { writeText } })
    const fresh = {
      connection: { id: 1, space_id: 1, actor: 'agent:1', label: 'Claude Code', created_at: 0, last_seen: null, revoked: false, connected: false },
      token: 'cj_secret_token_abcd',
      url: 'http://127.0.0.1:8020/mcp',
      command: 'cd run/mapping && export CONJURY_URL=http://127.0.0.1:8020 && claude --permission-mode default',
      start: '/mcp__conjury__map',
    }
    const { container } = wrap(<ConnectCard space={1} status={{ ...status, agent: { connected: false } }} fresh={fresh} />)
    expect(container.textContent).not.toContain('cj_secret_token')
    expect(screen.getByLabelText('Token').textContent).toBe('••••••••••••abcd')
    expect(screen.getByLabelText('Claude Code command').textContent).toContain('CONJURY_URL=http://127.0.0.1:8020')
    fireEvent.click(screen.getAllByRole('button', { name: 'Copy' })[1])
    expect(writeText).toHaveBeenCalledWith('cj_secret_token_abcd')
  })
})

describe('the setup steps', () => {
  it('say which step of four this is (shown on its own when narrow)', async () => {
    const { Steps } = await import('../shell/Header')
    const { container } = render(<Steps at={2} />)
    expect(container.querySelector('[aria-current="step"]')?.textContent).toBe('Outline · 3 of 4')
  })
})
