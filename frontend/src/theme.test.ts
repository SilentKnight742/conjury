/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

describe('theme', () => {
  it('is the G3 design theme, unchanged', () => {
    const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8')
    expect(read('./theme.css')).toBe(read('../../docs/design/archive/theme-g3.css'))
  })
})
