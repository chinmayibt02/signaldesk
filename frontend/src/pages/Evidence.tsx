import { useState } from 'react'
import { api } from '../api/client'
import type { EvidenceHit, Meta } from '../api/types'
import { BentoCard } from '../components/BentoCard'

const SOURCES = [
  'All',
  'annual_report',
  'quarterly_results',
  'earnings_call_transcript',
  'exchange_filing',
  'corporate_announcement',
  'macro',
  'news_article',
  'other',
]

type Props = {
  meta: Meta | null
}

export function Evidence({ meta }: Props) {
  const universe = meta?.universe ?? []
  const [query, setQuery] = useState('revenue')
  const [company, setCompany] = useState('All')
  const [source, setSource] = useState('All')
  const [rows, setRows] = useState<EvidenceHit[]>([])
  const [faith, setFaith] = useState<Record<string, number | string> | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const search = async () => {
    setLoading(true)
    setError('')
    try {
      const payload = await api.evidence({
        q: query,
        company,
        source_type: source,
      })
      setRows(payload.rows)
      try {
        const report = await api.faithfulness()
        setFaith(report as unknown as Record<string, number | string>)
      } catch {
        setFaith(null)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Evidence search failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="stack">
      <div>
        <h1 className="page-title">Evidence Explorer</h1>
        <p className="page-sub">Search ingested passages by keyword, company, and source type.</p>
      </div>

      <BentoCard>
        <div className="grid-3">
          <div className="field">
            <label htmlFor="ev-q">Search</label>
            <input id="ev-q" value={query} onChange={(event) => setQuery(event.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="ev-co">Company</label>
            <select id="ev-co" value={company} onChange={(event) => setCompany(event.target.value)}>
              <option value="All">All</option>
              {universe.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="ev-src">Source type</label>
            <select id="ev-src" value={source} onChange={(event) => setSource(event.target.value)}>
              {SOURCES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>
        </div>
        <button className="btn btn-primary" type="button" onClick={search} disabled={loading}>
          {loading ? 'Searching…' : 'Search evidence'}
        </button>
        {error ? (
          <div className="status-banner error" style={{ marginTop: '0.85rem' }}>
            {error}
          </div>
        ) : null}
      </BentoCard>

      {faith ? (
        <div className="grid-4">
          <BentoCard>
            <div className="metric-label">Cases</div>
            <div className="metric-value" style={{ fontSize: '1.6rem' }}>
              {String(faith.n_cases)}
            </div>
          </BentoCard>
          <BentoCard>
            <div className="metric-label">Validity</div>
            <div className="metric-value" style={{ fontSize: '1.6rem' }}>
              {(Number(faith.citation_validity_rate) * 100).toFixed(0)}%
            </div>
          </BentoCard>
          <BentoCard>
            <div className="metric-label">Supported precision</div>
            <div className="metric-value" style={{ fontSize: '1.6rem' }}>
              {(Number(faith.precision_supported) * 100).toFixed(0)}%
            </div>
          </BentoCard>
          <BentoCard>
            <div className="metric-label">Adversarial catch</div>
            <div className="metric-value" style={{ fontSize: '1.6rem' }}>
              {(Number(faith.adversarial_catch_rate) * 100).toFixed(0)}%
            </div>
          </BentoCard>
        </div>
      ) : null}

      <BentoCard>
        <h3>Matching passages</h3>
        {!rows.length ? (
          <div className="empty-state">No evidence matches yet. Run a search after ingesting documents.</div>
        ) : (
          <div className="stack">
            <p className="soft">{rows.length} passages matched.</p>
            {rows.map((row) => (
              <div
                key={row.evidence_id}
                style={{
                  padding: '0.9rem 1rem',
                  borderRadius: 16,
                  background: 'var(--bg-elevated)',
                  border: '1px solid var(--border)',
                }}
              >
                <strong>
                  {row.source_title || row.source_type} · {row.company_id}
                </strong>
                <p className="soft">
                  Published {row.publication_date || 'undated'} · page {row.page_number || 'n/a'} · section{' '}
                  {row.section || 'no section'}
                </p>
                <p className="prose">{row.text}</p>
                {row.source_url ? (
                  <a href={row.source_url} target="_blank" rel="noreferrer">
                    Open source document
                  </a>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </BentoCard>
    </div>
  )
}
