/** Agent and GitHub text is shown as text: no HTML, no images, no fetches. */
import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ChatMessages } from '../chat/Chat'
import type { Message } from '../api/types'
import { splitLinks } from './links'
import { SafeText } from './SafeText'

const NASTY = [
  '<img src="https://evil.example/pixel.gif" onerror="alert(1)">',
  '<b>bold</b><script>alert(2)</script><iframe src="https://evil.example"></iframe>',
  '![tracking](https://evil.example/md.png) and [a link](javascript:alert(3))',
  'see https://github.com/lumen-db/lumen/issues/431.',
].join('\n')

describe('SafeText', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    cleanup()
  })

  it('renders tags and markdown images as visible text, and fetches nothing', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    const { container } = render(
      <div>
        <SafeText text={NASTY} />
      </div>,
    )
    expect(container.querySelector('img, script, iframe, b')).toBeNull()
    expect(container.textContent).toContain('<img src="https://evil.example/pixel.gif"')
    expect(container.textContent).toContain('![tracking](https://evil.example/md.png)')
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it('links only plain http(s) URLs, shows the real URL, opens without a referrer', () => {
    const { container } = render(<SafeText text={NASTY} />)
    const links = [...container.querySelectorAll('a')]
    expect(links.map((a) => a.getAttribute('href'))).toEqual([
      'https://evil.example/pixel.gif',
      'https://evil.example',
      'https://evil.example/md.png',
      'https://github.com/lumen-db/lumen/issues/431',
    ])
    for (const a of links) {
      expect(a.textContent).toBe(a.getAttribute('href'))
      expect(a.getAttribute('rel')).toBe('noopener noreferrer')
      expect(a.getAttribute('target')).toBe('_blank')
    }
    expect(container.innerHTML).not.toContain('javascript:alert(3)"')
  })

  it('keeps trailing punctuation out of links', () => {
    expect(splitLinks('see https://a.example/x.')).toEqual([{ text: 'see ' }, { url: 'https://a.example/x' }, { text: '.' }])
  })

  it('applies to chat messages from the agent', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    const msg: Message = {
      id: 1,
      author: 'agent:1',
      time: 0,
      kind: 'reply',
      text: { value: NASTY, mark: 'outside' },
      reply_to: null,
    }
    const { container } = render(<ChatMessages messages={[msg]} />)
    expect(container.querySelector('img, script, iframe')).toBeNull()
    expect(container.textContent).toContain('<script>alert(2)</script>')
    expect(fetchSpy).not.toHaveBeenCalled()
  })
})
