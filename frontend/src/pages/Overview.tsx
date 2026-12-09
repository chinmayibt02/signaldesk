import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, inr, pct } from '../api/client'
import type { Forecast, Meta, PortfolioView } from '../api/types'
import { BentoCard } from '../components/BentoCard'
import { HoldingsBars } from '../components/HoldingsBars'
import { SectorDonut } from '../components/SectorDonut'
import { TxList } from '../components/TxList'

type Props = {
  meta: Meta | null
}

export function Overview({ meta }: Props) {
  const [portfolio, setPortfolio] = useState<PortfolioView | null>(null)
  const [forecast, setForecast] = useState<Forecast | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      setError('')
      try {
        const view = await api.portfolio()
        if (cancelled) return
        setPortfolio(view)
        const first = meta?.universe?.[0]
        if (first) {
          const latest = await api.forecastLatest(first)
          if (!cancelled) setForecast(latest.forecast)
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load overview')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [meta?.universe])

  const stats = portfolio?.stats
  const value = stats?.portfolio_value ?? 0
  const cash = stats?.cash ?? 0
  const allocation = stats?.sector_allocation ?? {}

  return (
    <div>
      <h1 className="page-title">Overview</h1>
      <p className="page-sub">
        Paper portfolio, sector mix, and research signals in one desk. Live data comes from your local
        Signal Desk database and models.
      </p>

      {error ? <div className="status-banner error">{error}</div> : null}
      {loading ? <div className="empty-state">Loading desk overview…</div> : null}

      {!loading && !error ? (
        <>
          <div className="overview-top">
            <BentoCard>
              <div className="metric-label">Paper portfolio value</div>
              <div className="metric-value" style={{ margin: '0.35rem 0 0.85rem' }}>
                {inr(value)}
              </div>
              <div className="soft" style={{ marginBottom: '1.1rem' }}>
                Cash {inr(cash)} · Sharpe {stats?.sharpe_ratio?.toFixed(3) ?? '—'} · Max DD{' '}
                {pct(stats?.max_drawdown ?? null, 2)}
              </div>
              <div className="btn-row" style={{ alignItems: 'center', justifyContent: 'space-between' }}>
                <div className="btn-row">
                  <Link className="btn btn-primary" to="/portfolio">
                    Place paper trade
                  </Link>
                  <Link className="btn btn-ghost" to="/research">
                    Run research
                  </Link>
                </div>
                <Link className="fab-arrow" to="/portfolio" aria-label="Open portfolio">
                  ↗
                </Link>
              </div>
            </BentoCard>

            <BentoCard lime>
              <span className="chip">PRIORITY</span>
              <h3 style={{ marginTop: '0.85rem' }}>Research signal</h3>
              {forecast ? (
                <>
                  <div className="metric-value">{pct(forecast.probability_outperform, 1)}</div>
                  <p style={{ margin: '0.5rem 0 1rem', fontWeight: 600 }}>
                    Model P(outperform {forecast.benchmark}) for {forecast.company_id} over{' '}
                    {forecast.target_horizon} sessions
                  </p>
                  <div className="btn-row">
                    <div
                      style={{
                        flex: 1,
                        background: 'rgba(22,56,44,0.1)',
                        borderRadius: 16,
                        padding: '0.75rem',
                      }}
                    >
                      <div className="soft" style={{ color: 'inherit', opacity: 0.75 }}>
                        Model
                      </div>
                      <strong>{forecast.model_name}</strong>
                    </div>
                    <div
                      style={{
                        flex: 1,
                        background: 'rgba(22,56,44,0.1)',
                        borderRadius: 16,
                        padding: '0.75rem',
                      }}
                    >
                      <div className="soft" style={{ color: 'inherit', opacity: 0.75 }}>
                        Quality
                      </div>
                      <strong>{forecast.data_quality_status}</strong>
                    </div>
                  </div>
                </>
              ) : (
                <>
                  <p style={{ fontWeight: 600, marginTop: '0.75rem' }}>
                    No stored forecast yet. Fit a model in Forecast Lab to light up this card.
                  </p>
                  <Link className="btn btn-primary" to="/forecast" style={{ display: 'inline-block' }}>
                    Open Forecast Lab
                  </Link>
                </>
              )}
            </BentoCard>
          </div>

          <div className="overview-bottom">
            <BentoCard>
              <h3>Sector mix</h3>
              <SectorDonut allocation={allocation} />
              {Object.keys(allocation).length ? (
                <ul className="soft" style={{ listStyle: 'none', padding: 0, margin: '0.5rem 0 0' }}>
                  {Object.entries(allocation).map(([sector, weight]) => (
                    <li key={sector} style={{ display: 'flex', justifyContent: 'space-between', padding: '0.2rem 0' }}>
                      <span>{sector}</span>
                      <strong style={{ color: 'var(--ink)' }}>{pct(weight)}</strong>
                    </li>
                  ))}
                </ul>
              ) : null}
            </BentoCard>

            <BentoCard>
              <h3>Holdings weight</h3>
              <div className="soft" style={{ marginBottom: '0.85rem' }}>
                Unrealised P&amp;L {inr(stats?.unrealised_pnl ?? 0)}
              </div>
              <HoldingsBars holdings={portfolio?.holdings ?? []} portfolioValue={value} />
            </BentoCard>

            <BentoCard>
              <h3>Recent paper activity</h3>
              <TxList transactions={portfolio?.transactions ?? []} />
            </BentoCard>
          </div>
        </>
      ) : null}
    </div>
  )
}
