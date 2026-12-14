import { describe, expect, it } from 'vitest'
import type { EventRow, RecordView } from '../api/types'
import { countLabel, field, fromLine, shortSource, sortSignals, strongestMark, summarise } from './format'

const ev = (over: Partial<EventRow>): EventRow => ({
  id: 1, space_id: 1, time: 0, actor: 'agent:1', on_behalf_of: 'user:1', cause_id: null,
  status: 'applied', tainted: false, operations: [], refusal: null, ...over,
})

describe('format', () => {
  it('names sources the way the design does', () => {
    expect(shortSource('github:lumen-db/lumen#431')).toBe('#431')
    expect(shortSource('github:lumen-db/lumen/bindings/python/src/cursor.rs')).toBe('cursor.rs')
    expect(shortSource('github:lumen-db/lumen')).toBe('GitHub')
    expect(shortSource('url:https://docs.python.org/3/')).toBe('docs.python.org')
    expect(fromLine(['github:lumen-db/lumen/README.md', 'github:lumen-db/lumen', 'self', null])).toBe('from README.md and GitHub')
  })

  it('orders signals red, blue, amber, gray', () => {
    const s = (severity: 'act_now' | 'needs_you' | 'watch' | 'changed') =>
      ({ severity, rule: severity, label: '', record: 1, tainted: false, sources: [] })
    expect(sortSignals([s('changed'), s('watch'), s('act_now'), s('needs_you')]).map((x) => x.severity)).toEqual([
      'act_now', 'needs_you', 'watch', 'changed',
    ])
  })

  it('uses the field map first, the conventions second', () => {
    const r = {
      cells: [
        { slot: 'title', value: 'T', mark: null },
        { slot: 'path', value: 'a/b.rs', mark: 'outside' },
        { slot: 'done', value: true, mark: null },
      ],
    } as unknown as RecordView
    expect(field(r, {}, 'main')).toBe('T')
    expect(field(r, { main: 'path' }, 'main')).toBe('a/b.rs')
    expect(field(r, {}, 'done')).toBe(true)
    expect(field(r, {}, 'quote')).toBeNull()
    expect(strongestMark(r.cells)).toBe('outside')
    expect(countLabel({ n: 7, done: 0, one: 'plan step', many: 'plan steps' })).toEqual(['0 of 7', 'plan steps'])
    expect(countLabel({ n: 1, one: 'file', many: 'files' })).toEqual(['1', 'file'])
  })

  it('summarises events for Activity', () => {
    const titles = new Map([[2, 'Getting started']])
    expect(summarise(ev({ operations: [{ op: 'create_node', id: 2, title: 'Getting started' }] }), titles).target).toBe('Getting started')
    const refused = summarise(
      ev({ status: 'refused', refusal: { index: 0, code: 'outline.approved_only', message: "create node 'Query planner': not in the outline you approved" } }),
      titles,
    )
    expect([refused.refused, refused.verb, refused.target]).toEqual([true, 'Refused:', "create node 'Query planner'"])
    const wrote = summarise(
      ev({ operations: [{ op: 'create_record', node: 2, shape: 'contrib.guide@1', cells: {}, source: 'github:o/r/CONTRIBUTING.md' }] }),
      titles,
    )
    expect([wrote.verb, wrote.target, wrote.source]).toEqual(['Wrote 1 record in', 'Getting started', 'from CONTRIBUTING.md'])
    const gap = summarise(ev({ operations: [{ op: 'create_record', node: 1, shape: 'core.gap@1', cells: { asked_for: 'diff view' } }] }), titles)
    expect([gap.gap, gap.target]).toEqual([true, 'diff view'])
  })
})

describe('canonicalRepo', () => {
  it('accepts owner/name, github.com and URLs inside the repo', async () => {
    const { canonicalRepo } = await import('./format')
    for (const given of [
      'pallets/itsdangerous',
      'github.com/pallets/itsdangerous',
      'https://github.com/pallets/itsdangerous',
      'http://www.github.com/pallets/itsdangerous/',
      'https://github.com/pallets/itsdangerous.git',
      'https://github.com/pallets/itsdangerous/tree/main/src',
    ])
      expect(canonicalRepo(given)).toBe('https://github.com/pallets/itsdangerous')
    for (const bad of ['itsdangerous', 'pallets/its/dangerous', 'https://gitlab.com/a/b', 'ftp://github.com/a/b'])
      expect(canonicalRepo(bad)).toBeNull()
  })
})
