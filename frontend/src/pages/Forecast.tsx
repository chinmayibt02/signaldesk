import { useEffect, useMemo, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, pct } from '../api/client'
import type { Forecast, Meta } from '../api/types'
import { BentoCard } from '../components/BentoCard'

type Props = {
  meta: Meta | null
}

export function ForecastPage({ meta }: Props) {
  const universe = meta?.universe ?? []
  const [ticker, setTicker] = useState('')
  const [forecast, setForecast] = useState<Forecast | null>(null)
  const [detail, setDetail] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!ticker && universe[0]) setTicker(universe[0])
  }, [ticker, universe])

  useEffect(() => {
    if (!ticker) return
    let cancelled = false
    ;(async () => {
      try {
        const payload = await api.forecastLatest(ticker)
        if (!cancelled) {
          setForecast(payload.forecast)
          setDetail('')
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load forecast')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [ticker])

  const fit = async () => {
    if (!ticker) return
    setLoading(true)
    setError('')
    setDetail('')
    try {
      const payload = await api.forecastFit(ticker)
      if (payload.status === 'insufficient') {
        setDetail(payload.detail)
        setForecast(null)
      } else {
        setForecast(payload.forecast)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Fit failed')
    } finally {
      setLoading(false)
    }
  }

  const metrics = forecast?.validation_metrics ?? {}
  const bins = useMemo(() => {
    const raw = metrics.calibration_bins
    if (!Array.isArray(raw)) return []
    return raw
      .map((item) => {
        if (!item || typeof item !== 'object') return null
        const row = item as Record<string, unknown>
        return {
          predicted: Number(row.mean_predicted),
          observed: Number(row.observed_rate),
          count: Number(row.count),
        }
      })
      .filter((item): item is { predicted: number; observed: number; count: number } =>
        Boolean(item && Number.isFinite(item.predicted) && Number.isFinite(item.observed)),
      )
  }, [metrics])

  const attribution = Array.isArray(metrics.feature_attribution)
    ? (metrics.feature_attribution as Array<Record<string, unknown>>).slice(0, 8)
    : []

  return (
    <div className="stack">
      <div>
        <h1 className="page-title">Forecast Lab</h1>
        <p className="page-sub">
          Probability of outperforming the configured benchmark comes from the numerical model, not
          from Groq.
        </p>
      </div>

      <BentoCard>
        <div className="field">
          <label htmlFor="fc-ticker">Company</label>
          <div className="control-inline">
            <select
              id="fc-ticker"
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
            <button className="btn btn-primary" type="button" onClick={fit} disabled={loading || !ticker}>
              {loading ? 'Fitting…' : `Fit model for ${ticker || '…'}`}
            </button>
          </div>
        </div>
        {detail ? <div className="status-banner warn">{detail}</div> : null}
        {error ? <div className="status-banner error">{error}</div> : null}
      </BentoCard>

      {!forecast ? (
        <div className="empty-state">No stored forecast for this company.</div>
      ) : (
        <>
          <div className="grid-3">
            <BentoCard lime>
              <div className="metric-label" style={{ color: 'inherit', opacity: 0.75 }}>
                P(outperform)
              </div>
              <div className="metric-value">{pct(forecast.probability_outperform, 2)}</div>
            </BentoCard>
            <BentoCard>
              <div className="metric-label">Horizon</div>
              <div className="metric-value" style={{ fontSize: '1.6rem' }}>
                {forecast.target_horizon}
              </div>
              <div className="soft">sessions vs {forecast.benchmark}</div>
            </BentoCard>
            <BentoCard>
              <div className="metric-label">Model</div>
              <div className="metric-value" style={{ fontSize: '1.2rem' }}>
                {forecast.model_name}
              </div>
              <div className="soft">{forecast.calibration_method}</div>
            </BentoCard>
          </div>

          <BentoCard>
            <p>
              In plain language: the model estimates about{' '}
              <strong>{pct(forecast.probability_outperform, 1)}</strong> chance that{' '}
              <strong>{forecast.company_id}</strong> beats <strong>{forecast.benchmark}</strong> over
              the next <strong>{forecast.target_horizon}</strong> trading sessions. That is a
              statistical estimate, not investment advice.
            </p>
            <div className="grid-4" style={{ marginTop: '1rem' }}>
              <div>
                <div className="metric-label">Test Brier</div>
                <strong>
                  {typeof metrics.test_brier === 'number' ? metrics.test_brier.toFixed(4) : '—'}
                </strong>
              </div>
              <div>
                <div className="metric-label">Base-rate Brier</div>
                <strong>
                  {typeof metrics.base_rate_brier === 'number'
                    ? metrics.base_rate_brier.toFixed(4)
                    : '—'}
                </strong>
              </div>
              <div>
                <div className="metric-label">Log loss</div>
                <strong>
                  {typeof metrics.test_log_loss === 'number' ? metrics.test_log_loss.toFixed(4) : '—'}
                </strong>
              </div>
              <div>
                <div className="metric-label">Data quality</div>
                <strong>{forecast.data_quality_status}</strong>
              </div>
            </div>
            {metrics.beats_base_rate === false ? (
              <div className="status-banner warn" style={{ marginTop: '0.85rem' }}>
                {String(metrics.honesty_note || 'Model does not beat the training base-rate constant.')}
              </div>
            ) : null}
            {metrics.beats_base_rate === true ? (
              <div className="status-banner ok" style={{ marginTop: '0.85rem' }}>
                Test Brier beats the training base-rate constant on this embargoed fold.
              </div>
            ) : null}
          </BentoCard>

          {attribution.length ? (
            <BentoCard>
              <h3>Feature attribution</h3>
              <ul>
                {attribution.map((item) => (
                  <li key={String(item.feature)}>
                    <code>{String(item.feature)}</code>:{' '}
                    {Number(item.importance ?? 0).toFixed(4)} ({String(item.method ?? '')})
                  </li>
                ))}
              </ul>
            </BentoCard>
          ) : null}

          <BentoCard>
            <h3>Calibration</h3>
            {!bins.length ? (
              <div className="empty-state">No calibration bins were stored for this forecast.</div>
            ) : (
              <div style={{ width: '100%', height: 320 }}>
                <ResponsiveContainer>
                  <LineChart data={bins}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(18,24,22,0.08)" />
                    <XAxis
                      dataKey="predicted"
                      type="number"
                      domain={[0, 1]}
                      tickFormatter={(v) => Number(v).toFixed(1)}
                    />
                    <YAxis domain={[0, 1]} tickFormatter={(v) => Number(v).toFixed(1)} />
                    <Tooltip />
                    <Line type="monotone" dataKey="observed" stroke="#16382c" strokeWidth={2} dot />
                    <Line
                      type="monotone"
                      dataKey="predicted"
                      stroke="#c6f04d"
                      strokeWidth={2}
                      strokeDasharray="6 4"
                      dot={false}
                      name="ideal"
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </BentoCard>
        </>
      )}
    </div>
  )
}
