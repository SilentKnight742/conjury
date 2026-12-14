/** What the thread shows: open or closed, and which message the wings follow. */
import { useCallback, useState } from 'react'

export function useThreadFocus(initiallyOpen: boolean) {
  const [open, setOpen] = useState(initiallyOpen)
  // The message whose citations the wings show (null: the latest reply).
  const [selected, setSelected] = useState<number | null>(null)
  // After you send, the reply lands in the thread: open it so it is never
  // missed, and let the wings follow the latest reply again.
  const sent = useCallback(() => {
    setSelected(null)
    setOpen(true)
  }, [])
  return { open, setOpen, selected, select: setSelected, sent }
}
