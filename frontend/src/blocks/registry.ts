/** The block registry: block key -> component, estimate and frame. */
import type { ReactNode } from 'react'
import type { CanvasObject } from '../api/types'
import {
  CiBlock,
  CodeBlock,
  CodeFileBlock,
  CommandBlock,
  CommitBlock,
  DiffBlock,
  ExcerptBlock,
  ExplanationBlock,
  FileBlock,
  FogBlock,
  IssueBlock,
  ListBlock,
  MapBlock,
  NoteBlock,
  NotPossible,
  PersonBlock,
  StepBlock,
  TestRunBlock,
  TrackerBlock,
  type BlockProps,
} from './blocks'
import { rows, text, val } from './fields'

export interface BlockSpec {
  render: (p: BlockProps) => ReactNode
  /** Before it is measured: blocks.md's sizes. */
  estimate: (obj: CanvasObject) => number
  /** Notes are mist with a folded corner; the fog has no card; the MAP is its own frame. */
  frame?: 'card' | 'note' | 'none'
}

const lines = (obj: CanvasObject, slot: string) => text(obj.fields, slot).split('\n').length

/** Every block in docs/design/blocks.md that this slice draws. */
export const BLOCKS: Record<string, BlockSpec> = {
  file: { render: FileBlock, estimate: () => 76 },
  codefile: { render: CodeFileBlock, estimate: (o) => 20 * Math.min(40, lines(o, 'code')) + 80 },
  ci: { render: CiBlock, estimate: (o) => 27 * rows(o.fields, 'runs').length + 110 },
  code: { render: CodeBlock, estimate: (o) => Math.round(17.8 * Math.min(12, lines(o, 'code')) + 46) },
  command: { render: CommandBlock, estimate: () => 76 },
  note: { render: NoteBlock, estimate: () => 76, frame: 'note' },
  explanation: { render: ExplanationBlock, estimate: () => 120 },
  step: { render: StepBlock, estimate: () => 120 },
  issue: { render: IssueBlock, estimate: () => 104 },
  list: { render: ListBlock, estimate: (o) => 24 * rows(o.fields, 'rows').length + 70 },
  tracker: { render: TrackerBlock, estimate: (o) => 24 * rows(o.fields, 'rows').length + 92 },
  person: { render: PersonBlock, estimate: () => 88 },
  excerpt: { render: ExcerptBlock, estimate: () => 104 },
  commit: { render: CommitBlock, estimate: () => 70 },
  // 18 px per line + 46 (blocks.md), at most 12 lines, plus the reason and footer.
  diff: { render: DiffBlock, estimate: (o) => 18 * Math.min(12, lines(o, 'diff')) + 96 },
  // 26 px per row + head and footer.
  test_run: { render: TestRunBlock, estimate: (o) => 26 * Math.min(8, rows(o.fields, 'rows').length) + 80 },
  map: { render: MapBlock, estimate: () => 700, frame: 'none' },
  fog: { render: FogBlock, estimate: (o) => Number(val(o.fields, 'height') ?? 64), frame: 'none' },
}

/** Blocks the design has that come later: task records, decisions, connectors. */
export const LATER_BLOCKS = ['decision', 'task_record', 'message']

export function blockFor(key: string): BlockSpec {
  return BLOCKS[key] ?? { render: NotPossible, estimate: () => 90 }
}
