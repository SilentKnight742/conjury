/**
 * The block renderer: every block in docs/design/blocks.md this slice draws
 * has a renderer, an unknown block says "Not possible yet", and every field
 * from GitHub or the agent renders as text: no raw HTML, no images, links
 * show their real URL, nothing is fetched or executed.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CanvasObject, Fields, LayerView } from '../api/types'

const HOSTILE = [
  '<img src="https://evil.example/x.png" onerror="window.__pwned=1">',
  '<script>window.__pwned=1</script><b>bold</b>',
  '![tracker](https://evil.example/pixel.png)',
  '[click me](javascript:window.__pwned=1)',
  'javascript:window.__pwned=1',
  '<a href="javascript:window.__pwned=1">x</a> https://example.com/real?a=1',
].join(' ')

const layer: LayerView = {
  node: {
    id: 1, title: HOSTILE, kind: 'code.repo', explored: 'mapped', short: HOSTILE, summary: null, count: 1,
    count_unit: HOSTILE, signal: null, signals: 0, badges: [], inside: { count: 1, label: HOSTILE },
  },
  trail: [{ id: 1, title: HOSTILE, kind: 'code.repo' }],
  depth: 1,
  children: [
    {
      id: 2, title: HOSTILE, kind: 'code.area', explored: 'light', short: HOSTILE, summary: null, count: 3,
      count_unit: HOSTILE, signal: 'act_now', signals: 1, badges: [{ label: HOSTILE, tone: 'act_now' }],
      inside: { count: 0, label: null }, contents: [HOSTILE],
    },
  ],
  edges: [],
  stubs: [],
  now: 0,
}
const fake = vi.hoisted(() => ({ layer: vi.fn() }))
vi.mock('../api/client', () => ({ api: fake }))
fake.layer.mockImplementation(async () => layer)

import { BLOCKS, LATER_BLOCKS, blockFor } from './registry'

const fields = (slots: string[]): Fields =>
  Object.fromEntries(slots.map((s) => [s, { value: s === 'number' || s === 'progress' || s === 'start_line' || s === 'failing_issue' ? 3 : s === 'height' ? 64 : HOSTILE, mark: 'outside', source: 'github:x' }]))

const ALL_SLOTS = [
  'name', 'title', 'path', 'kind', 'language', 'role', 'summary', 'code', 'detail', 'body', 'question',
  'answer', 'number', 'description', 'where', 'rows', 'meta', 'progress', 'handle', 'text', 'sha', 'what',
  'who', 'when', 'start_line', 'marks', 'jobs', 'runs', 'live', 'failing', 'failing_issue', 'diff', 'reason',
]

const obj = (block: string): CanvasObject => ({
  id: 7,
  block,
  target: { type: block === 'map' ? 'node' : 'record', id: 1 },
  made_by: HOSTILE,
  tags: [{ widget: 1, record: 2, tag: HOSTILE, tainted: true }],
  fresh: null,
  fields: fields(block === 'fog' ? ['height'] : ALL_SLOTS),
  signal: { tone: 'fail', label: HOSTILE, tainted: true },
})

afterEach(cleanup)

function renderBlock(block: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const Block = blockFor(block).render
  return render(
    <QueryClientProvider client={qc}>
      <div><Block obj={obj(block)} ctx={{ now: 0, onEnter: () => undefined, onFullMap: () => undefined }} /></div>
    </QueryClientProvider>,
  )
}

describe('the block registry', () => {
  it('draws every block of blocks.md in this slice, and says what waits', () => {
    expect(Object.keys(BLOCKS).sort()).toEqual(
      ['ci', 'code', 'codefile', 'command', 'commit', 'diff', 'excerpt', 'explanation', 'file', 'fog', 'issue', 'list', 'map', 'note', 'person', 'step', 'test_run', 'tracker'].sort(),
    )
    for (const later of LATER_BLOCKS) expect(BLOCKS[later]).toBeUndefined()
  })

  it('draws a diff as added and removed lines, and a test run failing first', () => {
    const diff: CanvasObject = {
      ...obj('diff'),
      fields: {
        path: { value: 'src/signer.py', mark: 'outside' },
        diff: { value: '--- a/src/signer.py\n+++ b/src/signer.py\n@@ -1 +1 @@\n-old line\n+new line\n ctx', mark: 'outside' },
        added: { value: 1, mark: 'outside' },
        removed: { value: 1, mark: 'outside' },
      },
    }
    const Diff = BLOCKS.diff.render
    const d = render(<div>{Diff({ obj: diff, ctx: { now: 0, onEnter: () => undefined, onFullMap: () => undefined } })}</div>)
    expect(d.container.querySelector('.is-add')?.textContent).toContain('new line')
    expect(d.container.querySelector('.is-del')?.textContent).toContain('old line')
    expect(d.container.textContent).toContain('+1 −1')
    expect(d.container.textContent).not.toContain('+++')
    cleanup()
    const run: CanvasObject = {
      ...obj('test_run'),
      fields: {
        title: { value: 'pytest', mark: 'outside' },
        rows: { value: 'test_a · passed\ntest_b · failed · expected 2 rows, got 100\ntest_c · passed', mark: 'outside' },
      },
    }
    const Run = BLOCKS.test_run.render
    const t = render(<div>{Run({ obj: run, ctx: { now: 0, onEnter: () => undefined, onFullMap: () => undefined } })}</div>)
    const rows = [...t.container.querySelectorAll('.cj-testrow')].map((r) => r.textContent)
    expect(rows[0]).toContain('test_b')
    expect(rows[0]).toContain('expected 2 rows')
    expect(rows[1]).toContain('2 others')
  })

  it('dates changes and labels releases as releases', () => {
    const Commit = BLOCKS.commit.render
    const ctx = { now: Date.parse('2026-12-13T00:00:00Z'), onEnter: () => undefined, onFullMap: () => undefined }
    const change = (kind: string, sha: string | null): CanvasObject => ({
      ...obj('commit'),
      tags: [],
      fields: {
        what: { value: kind === 'release' ? '2.2.0' : 'Remove SLSA provenance', mark: 'outside' },
        who: { value: 'davidism', mark: 'outside' },
        when: { value: '2025-06-14T12:00:00Z', mark: 'outside' },
        kind: { value: kind, mark: 'outside' },
        sha: { value: sha, mark: 'outside' },
      },
    })
    const c = render(<div>{Commit({ obj: change('commit', 'b0410878b9e4'), ctx })}</div>)
    expect(c.container.textContent).toContain('b041087')
    expect(c.container.textContent).toContain('davidism · 14 Jun 2025')
    expect(c.container.textContent).not.toContain('ago')
    cleanup()
    const r = render(<div>{Commit({ obj: change('release', 'b0410878b9e4'), ctx })}</div>)
    expect(r.container.querySelector('.cj-badge, [class*="badge"]')?.textContent ?? r.container.textContent).toContain('release')
    expect(r.container.textContent).not.toContain('commit')
    expect(r.container.textContent).not.toContain('b041087')
  })

  it('fills node cards with the profile line and leaves out zero counts', async () => {
    const { NodeCard } = await import('./NodeCard')
    const { countLine } = await import('./fields')
    expect(countLine({ count: 0, count_unit: 'own tests' })).toBe('')
    expect(countLine({ count: 2, count_unit: 'files' })).toBe('2 files')
    const card = {
      id: 3, title: 'Serializers', kind: 'code.area', explored: 'light', count: 0, count_unit: 'areas of X',
      summary: { value: 'Signs any Python object, not just bytes.', mark: 'agent' as const },
      contents: [], signal: null, badges: [], touches: [], placed: true,
    }
    const { container } = render(<NodeCard card={card} onEnter={() => undefined} />)
    expect(container.textContent).toContain('Signs any Python object')
    expect(container.textContent).not.toContain('0 areas')
  })

  it('groups tags so they wrap under the name, three at most', async () => {
    const { Head } = await import('./parts')
    const tags = [1, 2, 3, 4, 5].map((i) => ({ widget: i, record: i, tag: `#43${i}`, tainted: false }))
    const { container } = render(<Head title="cursor.rs" tags={tags} />)
    const group = container.querySelector('.cj-tags')!
    expect(group.querySelectorAll('.cj-tag')).toHaveLength(4)
    expect(group.textContent).toContain('+2')
    expect(container.querySelector('.cj-title')?.textContent).toBe('cursor.rs')
  })

  it('scales the MAP down to its width, never up (run 2 clipped its last card)', async () => {
    const { MapGraph } = await import('./MapCards')
    const card = (id: number) => ({
      id, title: `Area ${id}`, kind: 'code.area', explored: 'light', short: '', summary: null, count: 1,
      count_unit: 'file', signal: null, signals: 0, badges: [], inside: { count: 0, label: null },
    })
    const cards = [1, 2, 3, 4, 5, 6, 7].map(card)
    const edges = [1, 2, 3, 4, 5, 6].map((i) => ({ from: i, to: i + 1, kind: 'uses', label: null, style: 'solid', tainted: false }))
    const wide = render(<MapGraph cards={cards} edges={edges as never} />)
    const full = parseFloat((wide.container.querySelector('.cj-mapfit') as HTMLElement).style.width)
    cleanup()
    const fit = render(<MapGraph cards={cards} edges={edges as never} maxWidth={full * 0.8} />)
    const box = fit.container.querySelector('.cj-mapfit') as HTMLElement
    expect(parseFloat(box.style.width)).toBeCloseTo(full * 0.8)
    expect((fit.container.querySelector('.cj-mapgraph') as HTMLElement).style.transform).toBe('scale(0.8)')
    cleanup()
    // Never below 0.75 (cards stay readable): past that it scrolls instead.
    const tight = render(<MapGraph cards={cards} edges={edges as never} maxWidth={full / 3} />)
    expect((tight.container.querySelector('.cj-mapgraph') as HTMLElement).style.transform).toBe('scale(0.75)')
    cleanup()
    const roomy = render(<MapGraph cards={cards} edges={edges as never} maxWidth={full * 2} />)
    expect((roomy.container.querySelector('.cj-mapgraph') as HTMLElement).style.transform).toBe('')
  })

  it('names the maker in footers, never a source', async () => {
    const { maker } = await import('./fields')
    expect(maker('Explainer · signer.py')).toBe('Explainer · signer.py')
    for (const source of ['self', 'github:pallets/itsdangerous', 'url:https://x.example', '', null])
      expect(maker(source)).toBe('Claude Code')
  })

  it('says "Not possible yet" for a block it does not have', () => {
    const { container } = renderBlock('gantt')
    expect(container.textContent).toContain('Not possible yet')
    expect(container.textContent).toContain('gantt')
  })

  it('estimates a height for every block before it is measured', () => {
    for (const key of Object.keys(BLOCKS)) expect(BLOCKS[key].estimate(obj(key))).toBeGreaterThan(0)
  })
})

describe('hostile content', () => {
  it.each([...Object.keys(BLOCKS), 'gantt'])('%s renders it as text: nothing fetched or run', async (block) => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    const w = window as unknown as { __pwned?: number }
    delete w.__pwned
    const { container, findAllByText } = renderBlock(block)
    if (block === 'map') await findAllByText(/evil\.example/)
    // No element came from the content: no images, scripts, bold, iframes.
    expect(container.querySelector('img, script, iframe, object, embed, b, svg image')).toBeNull()
    // The only links are plain http(s) URLs, showing the URL itself.
    for (const a of container.querySelectorAll('a')) {
      expect(a.getAttribute('href')).toMatch(/^https?:\/\//)
      expect(a.textContent).toBe(a.getAttribute('href'))
      expect(a.getAttribute('rel')).toContain('noreferrer')
    }
    // No element carries a script: no on* handler, no javascript: URL.
    for (const el of container.querySelectorAll('*'))
      for (const attr of el.attributes) {
        expect(attr.name.startsWith('on')).toBe(false)
        expect(attr.value.trim().toLowerCase().startsWith('javascript:')).toBe(false)
      }
    // The hostile markup is still there, as visible characters.
    if (block !== 'fog' && block !== 'gantt') expect(container.textContent).toContain('<img src=')
    expect(w.__pwned).toBeUndefined()
    expect(fetchSpy).not.toHaveBeenCalled()
    fetchSpy.mockRestore()
  })
})
