/** 01 before the space exists: the brief and the repo. */
import { Header, Steps } from '../shell/Header'
import { NewBriefForm, MayDo } from './Setup'

export function NewSpace() {
  return (
    <div className="screen">
      <Header crumbs={[{ label: 'Conjury', to: '/' }, { label: 'New space' }]} center={<Steps at={0} />} pill={{ tone: 'none', text: 'No agent connected' }} />
      <main className="setup dotted">
        <div className="setup-pair">
          <NewBriefForm />
          <section className="panel connect-card is-waiting" aria-label="Connect an agent">
            <h2>Connect an agent</h2>
            <p className="muted">
              Conjury does no thinking of its own. Your agent reads, proposes and writes; Conjury checks every write. Once the
              space exists, you get its MCP address and the Claude Code command here.
            </p>
            <MayDo />
          </section>
        </div>
      </main>
    </div>
  )
}
