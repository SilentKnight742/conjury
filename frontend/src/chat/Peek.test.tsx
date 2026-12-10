import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CanvasObject } from '../api/types'
import { Peek, type PeekItem } from './Peek'
import { hotLines } from './peekLines'

const EVIL = '<img src="https://evil.example/x.png" onerror="alert(1)"> ![x](https://evil.example/y.png)'

const cell = (value: unknown) => ({ value, mark: 'outside' })
const file: CanvasObject = {
  id: 5,
  block: 'file',
  target: { type: 'record', id: 50 },
  made_by: null,
  tags: [],
  fresh: null,
  signal: null,
  fields: {
    name: cell('cursor.rs'),
    path: cell('bindings/python/src/cursor.rs'),
    kind: cell('rs'),
    role: cell(EVIL),
    excerpt: cell('fn a() {}\nlet n = self.arraysize;\nOk(rows)'),
    excerpt_start: cell(139),
    hot_lines: cell('140'),
  },
}
const issue: CanvasObject = {
  ...file,
  id: -31,
  block: 'issue',
  fields: { number: cell(431), title: cell('fetchmany ignores size'), summary: cell(EVIL), url: cell('javascript:alert(2)') },
}
const item: PeekItem = {
  object: file,
  canvas: { id: 10, title: 'Python bindings' },
  section: 'Files',
  n: 2,
  related: [{ relation: 'issue', arrow: '↑', label: null, canvas: null, object: issue }],
}

afterEach(cleanup)

describe('the peek', () => {
  it('shows the lines the thread means, safely, with Copy lines', () => {
    const { container } = render(
      <Peek item={item} canBack={false} here={10} ctx={{ now: 0, onEnter: vi.fn(), onFullMap: vi.fn() }} side="right" onBack={vi.fn()} onOpen={vi.fn()} onShow={vi.fn()} onAsk={vi.fn()} onClose={vi.fn()} />,
    )
    const hot = container.querySelectorAll('.cj-codeline.is-hot')
    expect(hot).toHaveLength(1)
    expect(hot[0].textContent).toContain('140')
    expect(screen.getByRole('button', { name: 'Copy lines' })).toBeTruthy()
    expect(container.querySelector('img')).toBeNull()
    expect(container.textContent).toContain('<img src=')
  })

  it('labels related items by relation, previews on hover, opens on click', () => {
    const onOpen = vi.fn()
    const { container } = render(
      <Peek item={item} canBack here={10} ctx={{ now: 0, onEnter: vi.fn(), onFullMap: vi.fn() }} side="left" onBack={vi.fn()} onOpen={onOpen} onShow={vi.fn()} onAsk={vi.fn()} onClose={vi.fn()} />,
    )
    const chip = screen.getByRole('button', { name: /issue\s*#431 fetchmany ignores size/ })
    expect(chip.textContent).toContain('↑')
    fireEvent.pointerEnter(chip.parentElement!)
    expect(screen.getByRole('tooltip').textContent).toContain('<img src=')
    fireEvent.click(chip)
    expect(onOpen).toHaveBeenCalledWith(item.related[0])
    expect(screen.getByRole('button', { name: 'Back' })).toBeTruthy()
    expect(container.querySelector('a[href^="javascript"]')).toBeNull()
  })

  it('reads line ranges', () => {
    expect([...hotLines('139-141, 150', 160)]).toEqual([139, 140, 141, 150, 160])
    expect(hotLines('nonsense').size).toBe(0)
  })
})
