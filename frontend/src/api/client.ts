import type {
  EvidenceHit,
  Forecast,
  MarketRow,
  Meta,
  PortfolioView,
  ResearchResponse,
  ShockResult,
} from './types'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = (await response.json()) as { detail?: string }
      if (body.detail) detail = body.detail
    } catch {
      /* ignore */
    }
    throw new Error(detail || `Request failed (${response.status})`)
  }
  return response.json() as Promise<T>
}

export const api = {
  meta: () => request<Meta>('/api/meta'),
  market: () => request<{ rows: MarketRow[]; count: number }>('/api/market'),
  portfolio: () => request<PortfolioView>('/api/portfolio'),
  placeOrder: (body: {
    ticker: string
    side: 'buy' | 'sell'
    quantity: number
    sector?: string | null
  }) =>
    request<{
      status: string
      decision: { accepted: boolean; reason: string; sector_check: string }
      order?: { ticker: string; side: string; quantity: number; price: string }
    }>('/api/portfolio/orders', { method: 'POST', body: JSON.stringify(body) }),
  sector: (ticker: string) =>
    request<{ ticker: string; sector: string | null }>(`/api/sectors/${encodeURIComponent(ticker)}`),
  research: (ticker: string) =>
    request<ResearchResponse>(`/api/research/${encodeURIComponent(ticker)}`, { method: 'POST' }),
  evidence: (params: { q?: string; company?: string; source_type?: string }) => {
    const query = new URLSearchParams()
    if (params.q) query.set('q', params.q)
    if (params.company) query.set('company', params.company)
    if (params.source_type) query.set('source_type', params.source_type)
    const suffix = query.toString() ? `?${query}` : ''
    return request<{ rows: EvidenceHit[]; count: number }>(`/api/evidence${suffix}`)
  },
  faithfulness: () =>
    request<{
      n_cases: number
      citation_validity_rate: number
      precision_supported: number
      recall_supported: number
      adversarial_catch_rate: number
      naive_precision_supported: number
      ablation_note: string
    }>('/api/evidence/faithfulness'),
  forecastLatest: (ticker: string) =>
    request<{ forecast: Forecast | null }>(`/api/forecast/${encodeURIComponent(ticker)}`),
  forecastFit: (ticker: string) =>
    request<{ status: string; detail: string; forecast: Forecast | null }>(
      `/api/forecast/${encodeURIComponent(ticker)}`,
      { method: 'POST' },
    ),
  shock: (body: { name: 'rbi' | 'fraud' | 'poison'; company_id: string }) =>
    request<ShockResult>('/api/shock', { method: 'POST', body: JSON.stringify(body) }),
}

export function inr(value: number | string | null | undefined, digits = 2): string {
  const n = typeof value === 'string' ? Number(value) : (value ?? 0)
  if (!Number.isFinite(n)) return '—'
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: digits,
  }).format(n)
}

export function pct(value: number | null | undefined, digits = 1): string {
  if (value == null || !Number.isFinite(value)) return '—'
  return `${(value * 100).toFixed(digits)}%`
}
