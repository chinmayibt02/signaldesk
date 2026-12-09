import { useCallback, useEffect, useState } from 'react'
import { api, inr, pct } from '../api/client'
import type { Meta, PortfolioView } from '../api/types'
import { BentoCard } from '../components/BentoCard'
import { TxList } from '../components/TxList'

type Props = {
  meta: Meta | null
}

export function Portfolio({ meta }: Props) {
  const universe = meta?.universe ?? []
  const [view, setView] = useState<PortfolioView | null>(null)
  const [ticker, setTicker] = useState('')
  const [side, setSide] = useState<'buy' | 'sell'>('buy')
  const [quantity, setQuantity] = useState(1)
  const [sector, setSector] = useState('')
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const refresh = useCallback(async () => {
    const payload = await api.portfolio()
    setView(payload)
  }, [])

  useEffect(() => {
    if (!ticker && universe[0]) setTicker(universe[0])
  }, [ticker, universe])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        await refresh()
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load portfolio')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [refresh])

  useEffect(() => {
    if (!ticker) return
    let cancelled = false
    ;(async () => {
      try {
        const payload = await api.sector(ticker)
        if (!cancelled) setSector(payload.sector || '')
      } catch {
        if (!cancelled) setSector('')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [ticker])

  const submit = async () => {
    setLoading(true)
    setMessage(null)
    try {
      const result = await api.placeOrder({
        ticker,
        side,
        quantity,
        sector: sector || null,
      })
      if (result.decision?.accepted && result.order) {
        setMessage({
          kind: 'ok',
          text: `Accepted ${result.order.side} of ${result.order.quantity} ${result.order.ticker} at ${result.order.price}.`,
        })
      } else {
        setMessage({
          kind: 'error',
          text: `Rejected: ${(result.decision?.reason || 'unknown').replace(/_/g, ' ')}.`,
        })
      }
      await refresh()
    } catch (err) {
      setMessage({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Order failed',
      })
    } finally {
      setLoading(false)
    }
  }

  const stats = view?.stats

  return (
    <div className="stack">
      <div>
        <h1 className="page-title">Paper Portfolio</h1>
        <p className="page-sub">
          Simulated account only. No broker connection. Risk limits exist to reduce concentration in
          this simulated account.
        </p>
      </div>

      {error ? <div className="status-banner error">{error}</div> : null}

      <div className="grid-4">
        <BentoCard>
          <div className="metric-label">Portfolio value</div>
          <div className="metric-value" style={{ fontSize: '1.45rem' }}>
            {inr(stats?.portfolio_value ?? 0)}
          </div>
        </BentoCard>
        <BentoCard>
          <div className="metric-label">Cash</div>
          <div className="metric-value" style={{ fontSize: '1.45rem' }}>
            {inr(stats?.cash ?? 0)}
          </div>
        </BentoCard>
        <BentoCard>
          <div className="metric-label">Sharpe</div>
          <div className="metric-value" style={{ fontSize: '1.45rem' }}>
            {stats?.sharpe_ratio?.toFixed(4) ?? '—'}
          </div>
        </BentoCard>
        <BentoCard>
          <div className="metric-label">Max drawdown</div>
          <div className="metric-value" style={{ fontSize: '1.45rem' }}>
            {pct(stats?.max_drawdown ?? null, 2)}
          </div>
        </BentoCard>
      </div>

      <BentoCard>
        <p className="soft" style={{ marginTop: 0 }}>
          Realised P&amp;L {inr(stats?.realised_pnl ?? 0)} · Unrealised P&amp;L{' '}
          {inr(stats?.unrealised_pnl ?? 0)}
        </p>
        {stats?.sector_allocation && Object.keys(stats.sector_allocation).length ? (
          <p>
            <strong>Sector allocation:</strong>{' '}
            {Object.entries(stats.sector_allocation)
              .map(([key, value]) => `${key} ${pct(value)}`)
              .join(' · ')}
          </p>
        ) : null}
      </BentoCard>

      <BentoCard>
        <h3>Place paper order</h3>
        <div className="grid-3">
          <div className="field">
            <label htmlFor="pf-ticker">Ticker</label>
            <select id="pf-ticker" value={ticker} onChange={(event) => setTicker(event.target.value)}>
              {universe.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="pf-side">Side</label>
            <select
              id="pf-side"
              value={side}
              onChange={(event) => setSide(event.target.value as 'buy' | 'sell')}
            >
              <option value="buy">buy</option>
              <option value="sell">sell</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="pf-qty">Quantity</label>
            <input
              id="pf-qty"
              type="number"
              min={1}
              value={quantity}
              onChange={(event) => setQuantity(Math.max(1, Number(event.target.value) || 1))}
            />
          </div>
        </div>
        <div className="field">
          <label htmlFor="pf-sector">Sector</label>
          <input id="pf-sector" value={sector} onChange={(event) => setSector(event.target.value)} />
        </div>
        <button className="btn btn-primary" type="button" onClick={submit} disabled={loading || !ticker}>
          {loading ? 'Submitting…' : 'Submit paper order'}
        </button>
        {message ? (
          <div className={`status-banner ${message.kind === 'ok' ? 'ok' : 'error'}`} style={{ marginTop: '0.85rem' }}>
            {message.text}
          </div>
        ) : null}
      </BentoCard>

      <BentoCard>
        <h3>Holdings</h3>
        {!view?.holdings.length ? (
          <div className="empty-state">No paper holdings. The cash balance is the configured starting capital.</div>
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Ticker</th>
                  <th>Qty</th>
                  <th>Avg price</th>
                  <th>Mark</th>
                  <th>Sector</th>
                </tr>
              </thead>
              <tbody>
                {view.holdings.map((item) => (
                  <tr key={item.ticker}>
                    <td>{item.ticker}</td>
                    <td>{item.quantity}</td>
                    <td>{item.average_price}</td>
                    <td>{item.mark || '—'}</td>
                    <td>{item.sector || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </BentoCard>

      <div className="grid-2">
        <BentoCard>
          <h3>Recent transactions</h3>
          <TxList transactions={view?.transactions ?? []} />
        </BentoCard>
        <BentoCard>
          <h3>Recent rejections</h3>
          {!view?.rejections.length ? (
            <div className="empty-state">No rejections recorded.</div>
          ) : (
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    {Object.keys(view.rejections[0] ?? {}).map((key) => (
                      <th key={key}>{key}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {view.rejections.map((row, index) => (
                    <tr key={index}>
                      {Object.values(row).map((value, cell) => (
                        <td key={cell}>{value}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </BentoCard>
      </div>
    </div>
  )
}
