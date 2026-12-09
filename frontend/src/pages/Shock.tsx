import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Meta, ShockResult } from '../api/types'
import { BentoCard } from '../components/BentoCard'

const SCENARIOS = [
  { name: 'rbi' as const, label: 'Real RBI policy release', synthetic: false },
  { name: 'fraud' as const, label: 'Synthetic fraud allegation', synthetic: true },
  { name: 'poison' as const, label: 'Synthetic poisoned document', synthetic: true },
]

type Props = {
  meta: Meta | null
}

export function Shock({ meta }: Props) {
  const universe = meta?.universe ?? []
  const [company, setCompany] = useState('')
  const [scenario, setScenario] = useState<(typeof SCENARIOS)[number]['name']>('rbi')
  const [result, setResult] = useState<ShockResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!company && universe[0]) setCompany(universe[0])
  }, [company, universe])

  const selected = SCENARIOS.find((item) => item.name === scenario) ?? SCENARIOS[0]

  const run = async () => {
    if (!company) return
    setLoading(true)
    setError('')
    try {
      const payload = await api.shock({ name: scenario, company_id: company })
      setResult(payload)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Shock run failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="stack">
      <div>
        <h1 className="page-title">Market Shock Lab</h1>
        <p className="page-sub">
          Compare research before and after a real or synthetic shock document.
        </p>
      </div>

      <BentoCard>
        <div className="grid-2">
          <div className="field">
            <label htmlFor="sh-co">Company</label>
            <select id="sh-co" value={company} onChange={(event) => setCompany(event.target.value)}>
              {universe.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="sh-sc">Scenario</label>
            <select
              id="sh-sc"
              value={scenario}
              onChange={(event) => setScenario(event.target.value as typeof scenario)}
            >
              {SCENARIOS.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        {selected.synthetic ? (
          <div className="status-banner warn" style={{ marginBottom: '0.85rem' }}>
            This scenario is synthetic test data. It is not a claim about a real company.
          </div>
        ) : null}
        <button className="btn btn-primary" type="button" onClick={run} disabled={loading || !company}>
          {loading ? 'Running scenario…' : `Run scenario: ${selected.label}`}
        </button>
        {error ? (
          <div className="status-banner error" style={{ marginTop: '0.85rem' }}>
            {error}
          </div>
        ) : null}
      </BentoCard>

      {!result ? (
        <div className="empty-state">
          Run a scenario to compare the research record before and after the document.
        </div>
      ) : (
        <>
          <BentoCard>
            <span className="chip">{result.status}</span>
            <h3 style={{ marginTop: '0.75rem' }}>
              {result.name} · {result.label}
            </h3>
            <p className="soft">Reason: {result.reason || 'none'}</p>
            {result.label === 'synthetic_test' ? (
              <div className="status-banner warn">Synthetic test data</div>
            ) : null}
          </BentoCard>

          <div className="grid-2">
            <BentoCard>
              <h3>Before</h3>
              <p className="prose">{result.before_summary || 'No synthesis was stored.'}</p>
            </BentoCard>
            <BentoCard>
              <h3>After</h3>
              <p className="prose">{result.after_summary || 'No synthesis was stored.'}</p>
            </BentoCard>
          </div>

          <BentoCard>
            <h3>Measured changes</h3>
            <ul>
              <li>Evidence ids added: {result.evidence_ids_added?.join(', ') || 'none'}</li>
              <li>Claim status: {result.claim_status || 'n/a'}</li>
              <li>Forecast before: {result.forecast_before ?? '—'}</li>
              <li>Forecast after: {result.forecast_after ?? '—'}</li>
              <li>Automatic sale: {result.automatic_sale ? 'yes' : 'no'}</li>
              <li>
                Injection blocked:{' '}
                {Array.isArray(result.injection_blocked)
                  ? result.injection_blocked.join(', ') || 'none'
                  : result.injection_blocked
                    ? 'yes'
                    : 'no'}
              </li>
            </ul>
            {result.warnings?.length ? (
              <div className="status-banner warn">Warnings: {result.warnings.join('; ')}</div>
            ) : null}
          </BentoCard>
        </>
      )}
    </div>
  )
}
