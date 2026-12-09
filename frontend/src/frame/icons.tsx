/** Rail glyphs: 16 px, stroked in ink. A widget's icon is one of these keys. */
import type { ReactNode } from 'react'

const P: Record<string, ReactNode> = {
  overview: (
    <>
      <rect x="2.5" y="2" width="11" height="12" rx="2" />
      <path d="M5 5.5h6M5 8h6M5 10.5h4" />
    </>
  ),
  search: (
    <>
      <circle cx="7" cy="7" r="4.5" />
      <path d="M10.5 10.5 14 14" />
    </>
  ),
  file: <path d="M4 2h5l3 3v9H4z M9 2v3h3" />,
  history: (
    <>
      <circle cx="8" cy="8" r="6" />
      <path d="M8 4.5V8l2.5 1.5" />
    </>
  ),
  issues: (
    <>
      <circle cx="8" cy="8" r="6" />
      <circle cx="8" cy="8" r="1.4" fill="currentColor" />
    </>
  ),
  tests: (
    <>
      <circle cx="8" cy="8" r="6" />
      <path d="m5.3 8.2 1.9 1.9 3.6-3.8" />
    </>
  ),
  plan: <path d="M3 3.5h2v2H3zM7 4.5h6M3 9.5h2v2H3zM7 10.5h6" />,
  chat: <path d="M2.5 3h11v7.5H7L4 13v-2.5H2.5z" />,
  explain: (
    <>
      <circle cx="8" cy="8" r="6" />
      <path d="M6.3 6.3a1.8 1.8 0 1 1 2.5 1.6c-.5.3-.8.6-.8 1.2M8 11.3v.2" />
    </>
  ),
  list: <path d="M3 4h2M7 4h6M3 8h2M7 8h6M3 12h2M7 12h6" />,
  add: (
    <>
      <rect x="2" y="2" width="12" height="12" rx="2" strokeDasharray="2 2" />
      <path d="M8 5v6M5 8h6" />
    </>
  ),
}

export function Icon({ name }: { name: string }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {P[name] ?? P.list}
    </svg>
  )
}
