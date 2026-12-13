/** The thread: it opens at the latest message and follows new ones; sending
 * opens it; the wings show only what the current reply cites. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CanvasObject, ThreadMessage, ThreadRef } from '../api/types'
import { ThreadColumn } from './Thread'
import { useThreadFocus } from './threadFocus'
import { WING_MAX, currentReply, wingsOf } from './wings'

afterEach(cleanup)

const obj = (id: number): CanvasObject => ({
  id,
  block: 'file',
  target: { type: 'record', id: id * 10 },
  made_by: null,
  tags: [],
  fresh: null,
  signal: null,
  fields: { name: { value: `f${id}.py`, mark: 'outside' } },
})
const ref = (n: number, id = n): ThreadRef => ({ n, canvas: { id: 1, title: 'root' }, section: null, object: obj(id), related: [] })
const msg = (id: number, kind: ThreadMessage['kind'], refs: ThreadRef[] = [], text = `m${id}`): ThreadMessage => ({
  id,
  author: kind === 'user' ? 'user:1' : 'agent:1',
  time: id,
  kind,
  text: { value: text, mark: kind === 'user' ? null : 'agent' } as ThreadMessage['text'],
  reply_to: null,
  layer: { id: 1, title: 'root' },
  refs,
  card: null,
})

describe('wings', () => {
  const thread = [
    msg(1, 'user'),
    msg(2, 'reply', [ref(1), ref(2), ref(3)]),
    msg(3, 'user'),
    msg(4, 'action', [ref(9)]),
    msg(5, 'reply', [ref(1, 7), ref(2, 8)]),
  ]

  it('follow the latest reply, not the whole thread', () => {
    const w = wingsOf(currentReply(thread, null))
    expect([...w.right, ...w.left].map((r) => r.object.id).sort()).toEqual([7, 8])
  })

  it('follow the reply you selected', () => {
    const w = wingsOf(currentReply(thread, 2))
    expect(w.right.map((r) => r.n)).toEqual([1, 3])
    expect(w.left.map((r) => r.n)).toEqual([2])
  })

  it('are none when the reply cites nothing', () => {
    const w = wingsOf(currentReply([...thread, msg(6, 'reply')], null))
    expect(w.left).toEqual([])
    expect(w.right).toEqual([])
    expect(w.more).toBe(0)
  })

  it(`are at most ${WING_MAX}, the rest counted`, () => {
    const many = msg(7, 'reply', Array.from({ length: 10 }, (_, i) => ref(i + 1)))
    const w = wingsOf(many)
    expect(w.left.length + w.right.length).toBe(WING_MAX)
    expect(w.more).toBe(10 - WING_MAX)
    expect(w.right[0].n).toBe(1) // in citation order
  })
})

describe('the thread column', () => {
  function withHeight(scrollHeight: number) {
    vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(scrollHeight)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(200)
  }
  const props = { space: 1, hover: null, onHover: () => undefined, onOpenWidget: () => undefined, onChangeWidget: () => undefined }

  it('opens scrolled to the latest message and follows new ones', () => {
    withHeight(1000)
    const { rerender } = render(<ThreadColumn {...props} messages={[msg(1, 'user'), msg(2, 'reply')]} />)
    const log = screen.getByRole('log')
    expect(log.scrollTop).toBe(1000)
    withHeight(1400)
    rerender(<ThreadColumn {...props} messages={[msg(1, 'user'), msg(2, 'reply'), msg(3, 'reply')]} />)
    expect(log.scrollTop).toBe(1400)
  })

  it('stays where you scrolled up to', () => {
    withHeight(1000)
    const { rerender } = render(<ThreadColumn {...props} messages={[msg(1, 'user'), msg(2, 'reply')]} />)
    const log = screen.getByRole('log')
    log.scrollTop = 100
    fireEvent.scroll(log)
    withHeight(1400)
    rerender(<ThreadColumn {...props} messages={[msg(1, 'user'), msg(2, 'reply'), msg(3, 'reply')]} />)
    expect(log.scrollTop).toBe(100)
  })

  it('selects a citing reply on click', () => {
    const onSelect = vi.fn()
    render(<ThreadColumn {...props} messages={[msg(2, 'reply', [ref(1)]), msg(5, 'reply')]} current={5} onSelect={onSelect} />)
    fireEvent.click(screen.getByText('m2'))
    expect(onSelect).toHaveBeenCalledWith(2)
    fireEvent.click(screen.getByText('m5')) // cites nothing: nothing to select
    expect(onSelect).toHaveBeenCalledTimes(1)
  })
})

describe('sending', () => {
  it('opens the thread and lets the wings follow the latest reply', () => {
    const { result } = renderHook(() => useThreadFocus(false))
    act(() => result.current.select(2))
    expect(result.current.open).toBe(false)
    act(() => result.current.sent())
    expect(result.current.open).toBe(true)
    expect(result.current.selected).toBeNull()
  })
})
