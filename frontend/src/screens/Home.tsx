/** Home (undesigned): your spaces, and a new one. */
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import { Header } from '../shell/Header'
import { clock } from '../lib/format'

export function Home() {
  const spaces = useQuery({ queryKey: ['spaces'], queryFn: api.spaces })
  return (
    <div className="screen">
      <Header crumbs={[{ label: 'Conjury' }]} />
      <main className="setup dotted">
        <section className="panel home" aria-label="Your spaces">
          <header className="panel-head">
            <h1>Your spaces</h1>
            <Link className="btn btn-primary" to="/new">
              New space
            </Link>
          </header>
          {spaces.error && <p className="error-line" role="alert">{describeError(spaces.error)}</p>}
          {spaces.data && spaces.data.length === 0 && (
            <p className="muted">No spaces yet. Write a brief, connect Claude Code, and it builds one around it.</p>
          )}
          <ul className="space-list">
            {[...(spaces.data ?? [])].reverse().map((s) => (
              <li key={s.id}>
                <Link to={`/spaces/${s.id}`}>
                  <strong>{s.title}</strong>
                  <span className="faint mono">
                    #{s.id} · {new Date(s.created_at).toLocaleDateString('en-GB')} {clock(s.created_at)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </main>
    </div>
  )
}
