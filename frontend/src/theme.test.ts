/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

describe('theme', () => {
  it('is the design theme, unchanged', () => {
    const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8')
    expect(read('./theme.css')).toBe(read('../../docs/design/theme.css'))
  })
})
