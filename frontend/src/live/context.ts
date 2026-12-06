import { createContext, useContext } from 'react'
import type { EventRow, Severity } from '../api/types'

export interface EngineRow {
  kind: 'engine'
  key: string
  time: number
  severity: Severity
  label: string
  node: string
}

export type ActivityRow = { kind: 'event'; event: EventRow } | EngineRow

export interface Live {
  space: number
  activity: ActivityRow[]
  streamOpen: boolean
  /** Ids (nodes, records, widgets) created in the last moments. */
  fresh: Set<number>
  /** Records ticked in the last moments. */
  ticked: Set<number>
  /** Nodes being written to right now. */
  writing: Set<number>
}

export const LiveContext = createContext<Live | null>(null)

export function useLive(): Live {
  const live = useContext(LiveContext)
  if (!live) throw new Error('useLive outside <LiveSpace>')
  return live
}
