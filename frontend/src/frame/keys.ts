/**
 * The frame's keys: Backspace goes up one layer, M opens or closes the full
 * map, Esc closes the top thing (the full map, then the selection). Never
 * while you type, and never with a modifier held.
 */
export type KeyAction = 'up' | 'map' | 'close-map' | 'clear' | null

export interface KeyState {
  typing: boolean
  mapOpen: boolean
  selection: boolean
}

export function keyAction(e: { key: string; ctrlKey?: boolean; metaKey?: boolean; altKey?: boolean }, s: KeyState): KeyAction {
  if (s.typing || e.ctrlKey || e.metaKey || e.altKey) return null
  if (e.key === 'Escape') return s.mapOpen ? 'close-map' : s.selection ? 'clear' : null
  if (e.key === 'm' || e.key === 'M') return 'map'
  if (e.key === 'Backspace' && !s.mapOpen) return 'up'
  return null
}

export function isTypingTarget(t: EventTarget | null): boolean {
  return t instanceof HTMLElement && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName))
}
