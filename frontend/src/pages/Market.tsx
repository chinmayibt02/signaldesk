import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { MarketRow } from '../api/types'
import { BentoCard } from '../components/BentoCard'

export function Market() {
  const [rows, setRows] = useState<MarketRow[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const payload = await api.market()
        if (!cancelled) setRows(payload.rows)
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load market')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const stale = rows.filter((row) => row.freshness === 'stale').map((row) => row.ticker)

  return (
    <div className="stack">
      <div>
        <h1 className="page-title">Market Overview</h1>
        <p className="page-sub">Latest stored session prices for the configured Indian equity universe.</p>
      </div>

      {error ? <div className="status-banner error">{error}</div> : null}
      {loading ? <div className="empty-state">Loading prices…</div> : null}

      {!loading && !rows.length ? (
        <div className="empty-state">
          No stored prices yet. Run the market download before expecting figures on this page.
        </div>
      ) : null}

      {rows.length ? (
        <BentoCard>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', flexWrap: 'wrap' }}>
            <h3 style={{ margin: 0 }}>Price table</h3>
            <span className="soft">
              {rows.length} tickers · {stale.length} stale
            </span>
          </div>
          {stale.length ? (
            <div className="status-banner warn" style={{ margin: '0.85rem 0' }}>
              Stale prices: {stale.join(', ')}
            </div>
          ) : null}
          <div className="table-wrap" style={{ marginTop: '0.75rem' }}>
            <table className="data">
              <thead>
                <tr>
                  <th>Ticker</th>
                  <th>Close</th>
                  <th>Volume</th>
                  <th>Session</th>
                  <th>Freshness</th>
                  <th>Age</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.ticker}>
                    <td>{row.ticker}</td>
                    <td>{row.close}</td>
                    <td>{row.volume}</td>
                    <td>{row.session}</td>
                    <td>{row.freshness}</td>
                    <td>{row.age_days}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="soft" style={{ marginTop: '0.85rem' }}>
            Freshness uses the stored bar date. A session older than five days is marked stale.
          </p>
        </BentoCard>
      ) : null}
    </div>
  )
}
