import { Outlet } from 'react-router-dom'
import { PillNav } from './PillNav'

type Props = {
  model?: string
}

export function Shell({ model }: Props) {
  return (
    <div className="app-shell">
      <div className="disclaimer" role="note">
        <strong>Signal Desk</strong>
        <span>
          Educational research prototype — not investment advice. Paper trades only; forecasts are
          model probabilities, not guarantees.
        </span>
      </div>

      <header className="topbar">
        <div className="greeting">
          <div className="avatar" aria-hidden>
            SD
          </div>
          <div className="greeting-text">
            <span>Hello, researcher</span>
            <strong>Signal Desk</strong>
          </div>
        </div>

        <PillNav />

        <div className="topbar-actions">
          <button type="button" className="icon-btn" aria-label="Search" title="Search">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden>
              <circle cx="11" cy="11" r="7" stroke="currentColor" strokeWidth="2" />
              <path d="M20 20l-3.5-3.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
          <button type="button" className="icon-btn" aria-label="Model status" title={model || 'Model'}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden>
              <path
                d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinejoin="round"
              />
            </svg>
            {model && model !== 'not configured' ? <span className="badge">1</span> : null}
          </button>
        </div>
      </header>

      <Outlet />
    </div>
  )
}
