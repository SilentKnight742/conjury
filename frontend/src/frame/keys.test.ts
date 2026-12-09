import { describe, expect, it } from 'vitest'
import { keyAction } from './keys'

const idle = { typing: false, mapOpen: false, selection: false }

describe('the frame keys', () => {
  it('Backspace goes up, M opens the map', () => {
    expect(keyAction({ key: 'Backspace' }, idle)).toBe('up')
    expect(keyAction({ key: 'm' }, idle)).toBe('map')
    expect(keyAction({ key: 'M' }, idle)).toBe('map')
  })

  it('never while you type, or with a modifier', () => {
    expect(keyAction({ key: 'Backspace' }, { ...idle, typing: true })).toBeNull()
    expect(keyAction({ key: 'm' }, { ...idle, typing: true })).toBeNull()
    expect(keyAction({ key: 'm', ctrlKey: true }, idle)).toBeNull()
    expect(keyAction({ key: 'Backspace', metaKey: true }, idle)).toBeNull()
  })

  it('Esc closes the top thing: the map, then the selection', () => {
    expect(keyAction({ key: 'Escape' }, { ...idle, mapOpen: true, selection: true })).toBe('close-map')
    expect(keyAction({ key: 'Escape' }, { ...idle, selection: true })).toBe('clear')
    expect(keyAction({ key: 'Escape' }, idle)).toBeNull()
    expect(keyAction({ key: 'Backspace' }, { ...idle, mapOpen: true })).toBeNull()
  })
})
