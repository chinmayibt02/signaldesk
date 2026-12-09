export type Meta = {
  model: string
  universe: string[]
  benchmark: string
  guardrails: string[]
  llm_configured: boolean
}

export type MarketRow = {
  ticker: string
  close: string
  volume: string
  session: string
  freshness: string
  age_days: string
}

export type PortfolioStats = {
  portfolio_value: number
  cash: number
  portfolio_return: number | null
  sharpe_ratio: number | null
  max_drawdown: number | null
  realised_pnl: number
  unrealised_pnl: number
  risk_free_rate_annual: number
  risk_free_rate_note: string
  sector_allocation: Record<string, number>
}

export type Holding = {
  ticker: string
  quantity: number
  average_price: string
  sector: string
  mark: string
}

export type Transaction = {
  [key: string]: string
}

export type PortfolioView = {
  stats: PortfolioStats
  holdings: Holding[]
  prices: Record<string, string>
  transactions: Transaction[]
  rejections: Transaction[]
  sectors: Record<string, string>
  cash: string
}

export type Forecast = {
  forecast_id: string
  company_id: string
  prediction_date: string
  target_horizon: number
  benchmark: string
  probability_outperform: number
  model_name: string
  model_version: string
  calibration_method: string
  training_window: string
  validation_metrics: Record<string, unknown>
  data_quality_status: string
  created_at: string
}

export type ResearchReport = {
  report_id: string
  run_id: string
  company_id: string
  company_overview: string
  fundamental_analysis: string
  quantitative_analysis: string
  news_macro_analysis: string
  bull_case: string
  bear_case: string
  disagreements: string[]
  verified_claims: string[]
  unverified_claims: string[]
  main_risks: string[]
  missing_information: string[]
  cro_synthesis: string
  evidence_ids: string[]
  data_freshness: string
  model: string | null
  created_at: string
  status: string
  forecast_probability: string | null
}

export type ResearchResponse = {
  status: string
  detail: string
  report: ResearchReport | null
  brief: { headline: string; bullets: string[] } | null
}

export type EvidenceHit = {
  evidence_id: string
  company_id: string
  source_type: string
  source_title: string
  source_url: string
  publication_date: string
  page_number: string
  section: string
  text: string
}

export type ShockResult = {
  name: string
  label: string
  status: string
  reason: string
  source_url: string | null
  publication_date: string | null
  before_summary: string
  after_summary: string
  evidence_ids_added: string[]
  claim_status: string | null
  forecast_before: string | null
  forecast_after: string | null
  automatic_sale: boolean
  injection_blocked: string[] | boolean
  warnings: string[]
}
