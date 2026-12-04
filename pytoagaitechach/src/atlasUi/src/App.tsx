import './App.css'

const workspaceAreas = [
  {
    number: '01',
    title: 'Ticket intelligence',
    description:
      'Summaries, priorities, and next steps for incoming support requests.',
    status: 'Coming next',
  },
  {
    number: '02',
    title: 'Knowledge workspace',
    description:
      'Find trusted answers and keep useful support knowledge close at hand.',
    status: 'Coming next',
  },
  {
    number: '03',
    title: 'Agent workflows',
    description:
      'Bring human review and AI-assisted actions into one clear workflow.',
    status: 'Coming next',
  },
]

function App() {
  return (
    <main className="app-shell">
      <aside className="sidebar" aria-label="Main navigation">
        <a className="brand" href="/" aria-label="Atlas home">
          <span className="brand-mark" aria-hidden="true">
            A
          </span>
          <span>atlas</span>
        </a>

        <div className="workspace-label">WORKSPACE</div>
        <nav className="navigation">
          <a className="navigation-link active" href="#overview" aria-current="page">
            <span className="navigation-indicator" />
            Overview
          </a>
          <a className="navigation-link" href="#ticket-intelligence">
            <span className="navigation-indicator" />
            Tickets
          </a>
          <a className="navigation-link" href="#knowledge-workspace">
            <span className="navigation-indicator" />
            Knowledge
          </a>
          <a className="navigation-link" href="#agent-workflows">
            <span className="navigation-indicator" />
            Agents
          </a>
        </nav>

        <div className="sidebar-footer">
          <span className="status-dot" />
          <span>Frontend workspace</span>
        </div>
      </aside>

      <section className="main-panel" id="overview">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Atlas</span>
            <span className="breadcrumb-divider">/</span>
            <strong>Overview</strong>
          </div>
          <div className="profile" aria-label="Atlas workspace">
            <span className="profile-avatar">A</span>
            <span className="profile-label">Workspace</span>
          </div>
        </header>

        <div className="content">
          <section className="welcome">
            <div className="eyebrow">
              <span className="eyebrow-line" />
              SUPPORT OPERATIONS
            </div>
            <h1>
              Make every
              <br />
              conversation <span>count.</span>
            </h1>
            <p className="welcome-copy">
              Atlas brings your support work and AI-assisted workflows into one
              thoughtful workspace.
            </p>
            <div className="setup-note">
              <span className="setup-note-icon" aria-hidden="true">
                i
              </span>
              <p>
                Your React and TypeScript workspace is ready. API and LLM
                connections can be added as the next step.
              </p>
            </div>
          </section>

          <section className="areas-section" aria-labelledby="areas-heading">
            <div className="section-heading">
              <div>
                <div className="eyebrow">YOUR WORKSPACE</div>
                <h2 id="areas-heading">A clearer way to support</h2>
              </div>
              <span className="section-count">03 AREAS</span>
            </div>

            <div className="area-grid">
              {workspaceAreas.map((area) => (
                <article
                  className="area-card"
                  id={area.title.toLowerCase().replaceAll(' ', '-')}
                  key={area.number}
                >
                  <div className="card-topline">
                    <span className="area-number">{area.number}</span>
                    <span className="area-status">
                      <span className="status-dot" />
                      {area.status}
                    </span>
                  </div>
                  <div>
                    <h3>{area.title}</h3>
                    <p>{area.description}</p>
                  </div>
                  <span className="card-arrow" aria-hidden="true">
                    ↗
                  </span>
                </article>
              ))}
            </div>
          </section>

          <footer className="page-footer">
            <span>ATLAS COPILOT</span>
            <span>Built for thoughtful support.</span>
          </footer>
        </div>
      </section>
    </main>
  )
}

export default App
