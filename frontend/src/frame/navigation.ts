/**
 * Moving between layers. Only the person's own navigation records a visit
 * (`api.enter`): the agent reads a visit as the go-ahead to map that node's
 * next layer. Follow moves the camera after the agent, so its swap to
 * another canvas must never record one.
 */
import { useCallback, useEffect } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'

export type GoTo = (id: number, keep?: Record<string, string>, opts?: { visit?: boolean }) => void

export function useGoTo(space: number, onLeave: () => void): GoTo {
  const navigate = useNavigate()
  return useCallback(
    (id, keep = {}, { visit = true } = {}) => {
      if (visit) void api.enter(id).catch(() => undefined)
      onLeave()
      const q = new URLSearchParams(keep).toString()
      navigate((id === space ? `/spaces/${space}` : `/spaces/${space}/at/${id}`) + (q ? `?${q}` : ''))
    },
    [navigate, space, onLeave],
  )
}

/** Following to another canvas: a countdown, then the swap (no visit). */
export function useFollowSwap(away: number | null, goTo: GoTo, seconds: number, onCountdown: (left: number | null) => void) {
  useEffect(() => {
    if (away === null) return
    const started = Date.now()
    const t = window.setInterval(() => {
      const left = seconds - Math.floor((Date.now() - started) / 1000)
      if (left <= 0) {
        window.clearInterval(t)
        goTo(away, { follow: '1' }, { visit: false })
      } else onCountdown(left)
    }, 250)
    return () => {
      window.clearInterval(t)
      onCountdown(null)
    }
  }, [away, goTo, seconds, onCountdown])
}
