import { useEffect, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { api } from './api/client'
import type { Meta } from './api/types'
import { Shell } from './components/Shell'
import { Evidence } from './pages/Evidence'
import { ForecastPage } from './pages/Forecast'
import { Market } from './pages/Market'
import { Overview } from './pages/Overview'
import { Portfolio } from './pages/Portfolio'
import { Research } from './pages/Research'
import { Shock } from './pages/Shock'

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [bootError, setBootError] = useState('')

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const payload = await api.meta()
        if (!cancelled) setMeta(payload)
      } catch (err) {
        if (!cancelled) {
          setBootError(
            err instanceof Error
              ? err.message
              : 'Cannot reach the Signal Desk API. Start uvicorn on port 8000.',
          )
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <>
      {bootError ? (
        <div className="app-shell">
          <div className="status-banner error">{bootError}</div>
        </div>
      ) : null}
      <Routes>
        <Route element={<Shell model={meta?.model} />}>
          <Route index element={<Overview meta={meta} />} />
          <Route path="research" element={<Research meta={meta} />} />
          <Route path="market" element={<Market />} />
          <Route path="portfolio" element={<Portfolio meta={meta} />} />
          <Route path="evidence" element={<Evidence meta={meta} />} />
          <Route path="forecast" element={<ForecastPage meta={meta} />} />
          <Route path="shock" element={<Shock meta={meta} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </>
  )
}
