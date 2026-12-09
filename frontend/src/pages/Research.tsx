import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Meta, ResearchResponse } from '../api/types'
import { BentoCard } from '../components/BentoCard'

type Props = {
  meta: Meta | null
}

export function Research({ meta }: Props) {
  const universe = meta?.universe ?? []
  const [ticker, setTicker] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<ResearchResponse | null>(null)

  useEffect(() => {
    if (!ticker && universe[0]) setTicker(universe[0])
  }, [ticker, universe])

  const run = async () => {
    if (!ticker) return
    setLoading(true)
    setError('')
    try {
      const payload = await api.research(ticker)
      setResult(payload)
      if (payload.status === 'not_configured' || payload.status === 'invalid_company') {
        setError(payload.detail || payload.status)
      } else if (payload.status === 'already_running') {
        setError('A research run is already in progress.')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Research failed')
    } finally {
      setLoading(false)
    }
  }

  const report = result?.report

  return (
    <div className="stack">
      <div>
        <h1 className="page-title">Research Desk</h1>
        <p className="page-sub">
          Run the five-agent workflow for one company. Findings stay tied to evidence ids when the
          backend can verify them.
        </p>
      </div>

      <BentoCard>
        <div className="field">
          <label htmlFor="research-ticker">Company</label>
          <div className="control-inline">
            <select
              id="research-ticker"
              value={ticker}
              onChange={(event) => setTicker(event.target.value)}
              disabled={!universe.length}
            >
              {universe.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
            <button className="btn btn-primary" type="button" onClick={run} disabled={loading || !ticker}>
              {loading ? 'Running agents…' : `Start research for ${ticker || '…'}`}
            </button>
          </div>
        </div>
        {!meta?.llm_configured ? (
          <div className="status-banner warn" style={{ marginTop: '0.75rem' }}>
            Groq is not configured. Set GROQ_API_KEY and LLM_MODEL before expecting a live run.
          </div>
        ) : null}
        {error ? (
          <div className="status-banner error" style={{ marginTop: '0.75rem' }}>
            {error}
          </div>
        ) : null}
      </BentoCard>

      {!result && !loading ? (
        <div className="empty-state">Choose a company and start a run. Nothing is shown until the backend returns.</div>
      ) : null}

      {report ? (
        <>
          <BentoCard>
            <span className="chip">{report.status}</span>
            <h2 style={{ marginTop: '0.75rem' }}>{report.company_id}</h2>
            {result?.brief ? (
              <>
                <p className="prose" style={{ fontWeight: 650 }}>
                  {result.brief.headline}
                </p>
                <ul>
                  {result.brief.bullets.map((bullet) => (
                    <li key={bullet}>{bullet}</li>
                  ))}
                </ul>
              </>
            ) : null}
            <p className="soft">
              Data freshness: {report.data_freshness}. Model: {report.model || 'unavailable'}.
            </p>
          </BentoCard>

          <BentoCard>
            <h3>CRO synthesis</h3>
            <p className="prose">{report.cro_synthesis}</p>
          </BentoCard>

          <div className="agent-grid">
            <BentoCard>
              <h3>Fundamental</h3>
              <p className="prose">{report.fundamental_analysis}</p>
            </BentoCard>
            <BentoCard>
              <h3>Quantitative</h3>
              <p className="prose">{report.quantitative_analysis}</p>
            </BentoCard>
            <BentoCard>
              <h3>News &amp; macro</h3>
              <p className="prose">{report.news_macro_analysis}</p>
            </BentoCard>
            <BentoCard>
              <h3>Bull / Bear</h3>
              <p className="prose">
                <strong>Bull:</strong> {report.bull_case}
              </p>
              <p className="prose">
                <strong>Bear:</strong> {report.bear_case}
              </p>
            </BentoCard>
          </div>

          <div className="grid-2">
            <BentoCard>
              <h3>Verified claims</h3>
              <ul>
                {(report.verified_claims.length ? report.verified_claims : ['None.']).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </BentoCard>
            <BentoCard>
              <h3>Unverified claims</h3>
              <ul>
                {(report.unverified_claims.length ? report.unverified_claims : ['None.']).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </BentoCard>
          </div>
        </>
      ) : null}
    </div>
  )
}
