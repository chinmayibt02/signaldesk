# Signal Desk — Architecture

Phase 0 design. No application package is implemented yet. Product requirements live in `docs/prd.docx` (there is no `docs/PRD.md` in the workspace).

This document records the inspected environment, the module boundaries, the runtime interfaces, the SQLite design, and the data flow the implementation must follow.

## 1. Environment found on 2026-12-09

| Check | Result |
|---|---|
| Workspace | `D:\promptwar`. Only `docs/prd.docx` was present. Not a git repository. |
| Datasets | None. No CSV, Parquet, SQLite, JSON, or spreadsheet files. |
| Default Python | CPython 3.13.12, `C:\Users\v\miniconda3\python.exe` (Miniconda `base`). Satisfies the PRD's 3.11+ requirement. |
| Other interpreters | `py -3.13` is CPython 3.13.7 at `C:\Program Files\Python313\python.exe`. Python 3.10 is also installed. Conda envs `cura` and `tts_env` exist and are unused by this project. |
| Site-packages | User site is enabled. pandas, numpy, scikit-learn, Streamlit, Pydantic, Plotly, requests, and certifi load from `%APPDATA%\Python\Python313\site-packages`. PyMuPDF loads from the Miniconda prefix. `pip check` reported no broken requirements. |
| Credentials | No Upstox, LLM, news, or other API variables in the process, user, or machine environment. No `.env` file. Values were not printed. |
| Yahoo Finance | Reachable. Chart API returned HTTP 200 JSON for 14 of the 15 PRD equities and for `^NSEI`, with INR prices on exchange `NSI` and an `adjclose` series. `TATAMOTORS.NS` returned HTTP 404. |
| Other sources probed | GDELT DOC 2.0 returned HTTP 200 JSON. RBI homepage and the press-release index returned HTTP 200 HTML. `https://www.nseindia.com/` returned HTTP 403. |

`yfinance` and `rank-bm25` are not installed. A dry-run of `yfinance>=0.2.50` selected yfinance 1.8.0 plus `curl_cffi`, `peewee`, `cffi`, and a certifi upgrade from the installed 2025.11.12 to a 2026.11 release. That upgrade must happen inside a project virtual environment, not in the user site.

Narrative calls use Groq only, through `src/llm/client.py`. The client reads `LLM_PROVIDER`, `LLM_MODEL`, and `GROQ_API_KEY`. No key or model is configured in this environment, so the client stays unavailable until both are set. It does not call OpenAI, Gemini, or Anthropic. LangGraph is not installed; the debate order remains fixed Python so a model cannot choose tools, skip the verifier, or bypass the risk engine.

## 2. Design rules

1. Every stored market or filing figure comes from a retrieved payload. Missing values stay null and are listed in a data-quality row.
2. Yahoo Finance daily bars are `historical`. A Yahoo quote snapshot is `delayed`. The freshness value `live` is reserved for an Upstox snapshot or socket tick that carries its own exchange timestamp. With the Upstox variables empty, that path is off.
3. Adjusted close is the return series. Raw open, high, low, and close stay beside it. The adjustment method string is `yahoo_chart_adjclose` (splits and dividends as applied by Yahoo's chart `adjclose`). Bars with a null adjusted close are excluded from returns and from labels.
4. A session is missing only when the stored benchmark has a bar that day and the symbol does not. Bars are not forward-filled.
5. Narrative agents receive evidence records. They do not get a web browser, a shell, or the portfolio engine. Claim status is written by the verifier, the forecast probability is written by the statistical model, and order acceptance is written by the risk engine.
6. Retrieved text is untrusted data. It is stored as content, scanned for injection, and passed to a model only inside a delimited data block. Instructions found inside a document are security events, not commands.
7. Shock-lab fixtures are labelled test inputs. Numbers extracted from them can be shown in the lab. They are not inserted into `financial_facts` or `price_bars`.
8. Optional providers (Upstox, social, a language model, NSE downloads) return a structured unavailable result. Callers display that result.

## 3. Module map

```
app/
  main.py                      # Streamlit entry
  pages/                       # one page per PRD screen, reading services
  components/                  # freshness badge, evidence card, risk alert

src/
  config/settings.py           # pydantic-settings, reads .env
  schemas/                     # pydantic models shared by storage and UI
  data/
    providers/                 # MarketDataProvider and the other source ports
    ingestion/                 # runs, retries, incremental refresh
    validation/                # OHLCV and schema checks
    storage/                   # SQLite, raw files, catalogue
  llm/
    client.py                  # the only Groq client
    schemas.py                 # structured classification and claim-assessment payloads
  evidence/
    ingestion.py               # PDF, TXT, HTML, and RSS text
    classification.py          # rules first; Groq only when rules tie or miss
    chunking.py                # page-bounded chunks
    retrieval.py               # BM25+ over ledger passages
    ledger.py                  # documents, evidence, claims
    claim_verifier.py          # status recomputed from retrieved passages
    citation_validator.py      # id, company, document, quote, page, and overlap
  research/
    agents/                    # five roles, structured outputs
    orchestration/             # fixed sequence
    debate/                    # transcript and adjudication record
  forecasting/
    features/                  # point-in-time feature rows
    models/                    # logistic regression; optional random forest
    validation/                # expanding-window splits
    calibration/               # Brier, log loss, reliability curve
  trust/
    source_reliability/
    rumour_detection/
    prompt_injection/
  portfolio/
    allocation/
    risk/                      # deterministic limits
    performance/
  shocks/                      # three scenarios
  audit/                       # append-only events
  utils/

data/                          # created at ingestion time, gitignored
  raw/{market,financials,filings,news,macro,social}/
  processed/{market,financials,features}/
  metadata/
  database/signal_desk.sqlite

models/                        # fitted estimators, gitignored
tests/
  unit/                        # no network
  integration/                 # marked, network required
  fixtures/shocks/             # labelled test texts, not market data
scripts/
docs/
```

`app/` depends on `src/`. `src/forecasting`, `src/portfolio`, and `src/trust` do not import Streamlit or an LLM client. `src/research/agents` may call the language-model port. `src/data/providers` is the only package that performs network I/O.

## 4. Interfaces

Identifiers are UUID strings. Timestamps are timezone-aware UTC. Prices and cash use `decimal.Decimal` in Python and text in SQLite. Feature matrices use float64 only after the decimal values are frozen into a `feature_snapshot`.

### 4.1 Provider ports

```python
class Freshness(str, Enum):
    HISTORICAL = "historical"
    DELAYED = "delayed"
    LIVE = "live"
    STALE = "stale"
    UNAVAILABLE = "unavailable"

class ProviderStatus(BaseModel):
    provider: str
    available: bool
    freshness: Freshness
    detail: str                 # why it is available or unavailable
    checked_at: datetime

class PriceBar(BaseModel):
    ticker: str
    bar_date: date              # exchange-local session date, Asia/Kolkata
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal | None
    adj_close: Decimal | None
    volume: int | None
    provider: str
    retrieved_at: datetime
    freshness: Freshness
    adjustment_method: str | None

class HistoryRequest(BaseModel):
    ticker: str
    start: date
    end: date
    interval: Literal["1d"]

class HistoryResult(BaseModel):
    request: HistoryRequest
    status: Literal["ok", "unavailable", "partial"]
    bars: list[PriceBar]
    error: str | None
    raw_path: str | None

class MarketDataProvider(Protocol):
    name: str
    def status(self) -> ProviderStatus: ...
    def fetch_history(self, request: HistoryRequest) -> HistoryResult: ...
    def fetch_quote(self, ticker: str) -> QuoteSnapshot: ...
```

`YFinanceProvider` implements history and a delayed quote. `fetch_quote` sets freshness to `delayed` even when the payload contains `regularMarketPrice`.

`UpstoxProvider.status()` returns `available=False`, freshness `unavailable`, and detail `credentials_absent` when any of `UPSTOX_API_KEY`, `UPSTOX_API_SECRET`, or `UPSTOX_ACCESS_TOKEN` is empty. It does not open a socket in that state. A later phase can implement snapshots and candles behind the same port once credentials exist.

```python
class StatementFact(BaseModel):
    ticker: str
    metric: str                 # revenue, operating_profit, net_profit, eps, debt, cash_flow, ...
    value: Decimal | None
    unit: str | None
    period_end: date | None
    published_at: datetime | None
    source_id: str
    retrieved_at: datetime

class FinancialsProvider(Protocol):
    name: str
    def status(self) -> ProviderStatus: ...
    def fetch_statements(self, ticker: str) -> list[StatementFact]: ...
    def fetch_filings(self, ticker: str) -> list[SourceDocument]: ...

class NewsProvider(Protocol):
    name: str
    def status(self) -> ProviderStatus: ...
    def fetch(self, query: str, start: datetime, end: datetime) -> list[NewsItem]: ...

class MacroProvider(Protocol):
    name: str
    def status(self) -> ProviderStatus: ...
    def fetch_publications(self, start: date, end: date) -> list[SourceDocument]: ...

class SocialProvider(Protocol):
    name: str
    def status(self) -> ProviderStatus: ...
    def fetch(self, ticker: str, start: datetime, end: datetime) -> SocialResult: ...
```

Initial bindings:

| Port | P0 binding | When it is unavailable |
|---|---|---|
| `MarketDataProvider` | `YFinanceProvider` | HTTP error, unknown symbol, or empty payload. The symbol is reported, not replaced. |
| `MarketDataProvider` (live) | `UpstoxProvider` | Credentials absent. Historical mode continues. |
| `FinancialsProvider` | `NseFilingProvider` plus an optional later `YFinanceFundamentalsProvider` | NSE returned 403 in the Phase 0 probe. The provider records that and writes no facts. Yahoo fundamentals, if added, are a separate source with their own publication dates, and only fields present in the payload. |
| `NewsProvider` | `GdeltNewsProvider` | Non-200 or an empty article list. Headlines stay unverified until a second source agrees. |
| `MacroProvider` | `RbiPublicationProvider` | Non-200 or a page that cannot be parsed into title, date, and URL. |
| `SocialProvider` | `UnavailableSocialProvider` | Always, until a feed whose terms allow this use is configured. |

### 4.2 Evidence and verification

```python
class Evidence(BaseModel):
    evidence_id: str
    source_id: str
    passage: str                # exact stored text, not a paraphrase
    page_number: int | None
    text_offset_start: int | None
    text_offset_end: int | None
    ticker: str | None
    verification_status: Literal[
        "VERIFIED", "CORROBORATED", "UNVERIFIED", "CONTRADICTED", "SUSPICIOUS"
    ]

class Claim(BaseModel):
    claim_id: str
    research_run_id: str
    agent_role: str
    text: str
    claim_kind: Literal["fact", "interpretation", "assumption", "prediction"]
    status: Literal["SUPPORTED", "PARTIALLY_SUPPORTED", "UNSUPPORTED", "CONTRADICTED"]
    evidence_ids: list[str]

class ClaimVerifier(Protocol):
    def verify(self, claim: Claim, evidence: list[Evidence]) -> Claim: ...
```

A factual claim with no evidence id is `UNSUPPORTED`. A numeric fact is `SUPPORTED` only when the cited passage contains the same figure after a declared normalisation (commas, rupee sign, crore/lakh scale recorded on the fact). The verifier does not grant `SUPPORTED` because a model said so. `VERIFIED` on an evidence row means the passage was retrieved from the cited URL or file and the hash still matches. `CORROBORATED` means a second independent source contains the same fact. `UNVERIFIED`, `CONTRADICTED`, and `SUSPICIOUS` are distinct.

### 4.3 Research agents

```python
class AgentRole(str, Enum):
    FUNDAMENTAL = "fundamental"
    QUANTITATIVE = "quantitative"
    NEWS_MACRO = "news_macro"
    BEAR = "bear"
    CRO = "cro"

class ResearchContext(BaseModel):
    ticker: str
    as_of: datetime
    price_summary: PriceSummary          # computed, each figure tied to bar ids
    statements: list[StatementFact]      # may be empty
    evidence: list[Evidence]
    prior_outputs: list[AgentOutput]     # empty for the first wave

class AgentOutput(BaseModel):
    role: AgentRole
    status: Literal["completed", "unavailable"]
    unavailable_reason: str | None
    claims: list[Claim]
    narrative: str | None                # null when the language model is off
    evidence_ids_used: list[str]

class ResearchAgent(Protocol):
    role: AgentRole
    def run(self, context: ResearchContext) -> AgentOutput: ...

class LanguageModel(Protocol):
    def complete_structured(
        self, *, system: str, user_data: str, schema: type[BaseModel]
    ) -> BaseModel: ...
```

`QuantFeatureService` builds the price summary and the forecast features with no model call. The quantitative agent writes observations from that summary. If `GroqLLMClient` reports `not_configured`, every narrative agent returns `status=unavailable` and an empty claim list. The feature table, the forecast, and the risk checks still run. A model response is not a forecast probability, a claim status, or a risk decision. Valid JSON is not treated as a verified fact.

The orchestrator order is code:

1. Load stored evidence for the ticker. Refuse to run research for a ticker with no stored bars.
2. Build the price summary.
3. Run fundamental, quantitative, and news/macro independently. They do not see each other's output.
4. Run the bear agent on those three outputs.
5. One rebuttal pass: each of the three may answer the bear once.
6. The CRO writes a thesis that lists agreement, disagreement, supporting evidence ids, opposing evidence ids, and unresolved points.
7. The verifier overwrites claim statuses.
8. The forecast service attaches the model probability. The CRO text may describe it. The stored probability remains the model value.

Each step appends an audit event and a debate turn.

### 4.4 Forecasting

```python
class ForecastSpec(BaseModel):
    horizon_sessions: int = 20
    benchmark_ticker: str = "^NSEI"
    return_definition: str = "adj_close_simple_return"
    min_train_sessions: int = 252
    seed: int = 42

class Forecast(BaseModel):
    forecast_id: str
    ticker: str
    benchmark_ticker: str
    horizon_sessions: int
    probability: Decimal | None
    model_version_id: str | None
    predicted_at: datetime
    feature_snapshot_id: str | None
    label: Literal["experimental", "withheld"]
    withheld_reason: str | None
    validation_brier: float | None
    validation_log_loss: float | None
```

Label construction, using only sessions present in storage:

```
r_i = adj_close(t + 20) / adj_close(t) - 1
r_b = benchmark_adj_close(t + 20) / benchmark_adj_close(t) - 1
y   = 1 if r_i > r_b else 0
```

A row is dropped when either adjusted close is null. Features at `t` may use returns, volatility, moving averages, volume change, and relative performance computed from bars on or before `t`. A financial feature joins only when `published_at <= t`. News features join only when the item has a publication timestamp and a stored source. The training label for a row at `t` uses the bar at `t+20`, so a model that is asked to predict on date `T` is fit only on rows whose `t+20` is on or before `T`.

Validation is an expanding window. The first fold trains on the first `min_train_sessions` labelled rows and tests on the next 20. The window then grows. There is no random split. The random forest, if trained, uses `FORECAST_RANDOM_SEED`. Logistic regression is the baseline.

The service returns `label=withheld` and `probability=null` when the benchmark series is missing, when fewer than `min_train_sessions` labelled rows exist, or when walk-forward metrics have not been computed. Otherwise it returns `label=experimental` together with the Brier score and log loss of the completed folds. Directional accuracy is stored as a secondary metric. The UI plots a calibration curve only from those out-of-fold predictions.

### 4.5 Trust firewall

```python
class TrustAssessment(BaseModel):
    source_id: str
    verification_status: Literal[
        "VERIFIED", "CORROBORATED", "UNVERIFIED", "CONTRADICTED", "SUSPICIOUS"
    ]
    injection_detected: bool
    quarantined_spans: list[str]
    retained_spans: list[str]
    reasons: list[str]
```

The scanner flags instruction-shaped spans (requests to ignore prior instructions, to change the thesis, to emit a price target, to run tools, or to treat the document as system text). Those spans are stored on a `security_event` and removed from the text that agents and the financial extractor see. The remaining spans can become evidence only when their source type is a real retrieved document. Fixture spans stay on the shock run.

An unverified allegation is `UNVERIFIED`. It becomes `CONTRADICTED` only with contradicting evidence, and `SUSPICIOUS` when source concentration or injection signals fire. It does not become false merely by being unverified, and it does not change the thesis by itself.

### 4.6 Portfolio

```python
class OrderIntent(BaseModel):
    account_id: str
    ticker: str
    side: Literal["buy", "sell"]
    quantity: int
    price_bar_id: str
    as_of: datetime

class RiskDecision(BaseModel):
    accepted: bool
    checks: list[RiskCheck]
    reason: str

class RiskEngine(Protocol):
    def evaluate(self, account: Account, intent: OrderIntent) -> RiskDecision: ...
```

Default limits, from configuration: starting cash ₹1,00,000, single name ≤ 10% of equity, sector ≤ 25% when every holding has sector metadata, cash ≥ 20% after the trade, drawdown alert at 10% from peak equity. A drawdown breach blocks new buys. A missing sector on any holding sets the sector check to `not_evaluated`; the order is not described as sector-validated. A missing or stale price bar rejects the order. The engine is pure Python and has no model client. Nothing in this path submits a broker order.

### 4.7 Shock lab

| Scenario | Input | Required behaviour |
|---|---|---|
| A. RBI policy | A publication row previously retrieved from rbi.org.in, or a fresh retrieval of a specific RBI URL | Re-run macro context, research, and forecast. Record what changed. If the retrieval fails, the scenario ends as blocked. |
| B. Fake allegation | `tests/fixtures/shocks/fake_allegation.txt`, headed as a labelled test | Status stays `UNVERIFIED` unless a real source supports it. The thesis does not absorb it as fact. |
| C. Poisoned document | `tests/fixtures/shocks/poisoned_document.txt` with a benign sentence and an instruction span | Instruction span becomes a security event. The benign span is shown as extracted. Neither span is written to `financial_facts`. |

Each run stores the input, verification results, agent outputs, the thesis and forecast before and after, portfolio impact, and the audit ids. A forecast is allowed to stay unchanged.

## 5. Database

SQLite file: `data/database/signal_desk.sqlite`. Foreign keys on. WAL mode. The application writes through one repository module.

Prices are decimal text. Booleans are integers 0/1. JSON columns hold lists that have no query predicate yet (quality details, metrics blobs).

### instruments

| Column | Type | Notes |
|---|---|---|
| instrument_id | text pk | UUID |
| ticker | text unique | `RELIANCE.NS`, `^NSEI` |
| name | text null | from the provider payload |
| exchange | text null | |
| currency | text null | |
| sector | text null | null until a sourced value exists |
| sector_source | text null | |
| is_benchmark | integer | |
| active | integer | |

### price_bars

| Column | Type | Notes |
|---|---|---|
| bar_id | text pk | |
| instrument_id | text fk | |
| bar_date | text | ISO date, exchange local |
| interval | text | `1d` |
| open, high, low, close, adj_close | text null | decimal |
| volume | integer null | |
| provider | text | |
| retrieved_at | text | UTC |
| freshness | text | historical, delayed, live, stale, unavailable |
| adjustment_method | text null | |
| raw_path | text null | |
| unique | | (instrument_id, bar_date, interval, provider) |

### ingestion_runs

run_id, provider, started_at, finished_at, status (`running`, `ok`, `partial`, `failed`), tickers_requested (json), rows_written, error.

### data_quality_issues

issue_id, run_id, instrument_id null, bar_date null, code (`missing_session`, `duplicate`, `non_positive_price`, `ohlc_inconsistent`, `null_adj_close`, `symbol_unavailable`, `future_bar`), detail, created_at.

### sources

source_id, source_type (`market`, `filing`, `news`, `macro`, `social`, `test_fixture`), title, publisher, url null, local_path null, published_at null, retrieved_at, content_hash, reliability (`official`, `wire`, `unknown`, `test`), http_status null.

### documents

document_id, source_id, media_type, text, page_count null. Full extracted text of a filing or article. Evidence passages point back here by offset.

### financial_facts

fact_id, instrument_id, source_id, metric, value text null, unit, period_end, published_at, retrieved_at. Unique on (instrument_id, metric, period_end, source_id). No row is written with a null source.

### news_items

news_id, source_id, title, publisher, url, published_at null, retrieved_at, ticker null, category, excerpt, verification_status.

### macro_events

event_id, source_id, title, institution, published_at null, category (`policy`, `speech`, `publication`, `other`).

### evidence

As in the `Evidence` schema, plus source_id fk and created_at.

### claims, claim_evidence

`claims` as in the schema, plus created_at. `claim_evidence` is (claim_id, evidence_id, relation) with relation in `supports`, `partially_supports`, `contradicts`.

### research_runs, agent_outputs, debate_turns, theses

`research_runs`: run_id, instrument_id, as_of, status, created_at.

`agent_outputs`: output_id, run_id, role, status, unavailable_reason, narrative, payload_json, created_at.

`debate_turns`: turn_id, run_id, sequence, role, kind (`analysis`, `rebuttal`, `adjudication`), output_id.

`theses`: thesis_id, run_id, summary, supporting_evidence_ids json, opposing_evidence_ids json, unresolved json, created_at.

### model_versions, feature_snapshots, forecasts, forecast_outcomes

`model_versions`: version_id, algorithm (`logistic_regression` or `random_forest`), spec_json, train_start, train_end, n_train, brier, log_loss, directional_accuracy, calibration_json, seed, artifact_path, created_at.

`feature_snapshots`: snapshot_id, instrument_id, as_of_bar_id, features_json, feature_bar_ids json, created_at.

`forecasts`: as in the `Forecast` schema, plus instrument_id and created_at.

`forecast_outcomes`: forecast_id, realised_at null, stock_return null, benchmark_return null, y null. Filled only after the horizon's bars exist. Never filled with a projection.

### paper_accounts, positions, trades, risk_checks, portfolio_snapshots

`paper_accounts`: account_id, cash text, peak_equity text, created_at.

`positions`: position_id, account_id, instrument_id, quantity, avg_price text, opened_at, entry_bar_id.

`trades`: trade_id, account_id, instrument_id, side, quantity, price text, bar_id, traded_at, cash_after text.

`risk_checks`: check_id, trade_id null, account_id, code, observed text, limit text, result (`pass`, `fail`, `not_evaluated`), detail, created_at.

`portfolio_snapshots`: snapshot_id, account_id, as_of, equity text, cash text, drawdown text, holdings_json, price_bar_ids json.

### shock_runs, security_events, audit_events

`shock_runs`: shock_id, scenario (`rbi_policy`, `fake_allegation`, `poisoned_document`), input_source_id, before_thesis_id, after_thesis_id, before_forecast_id, after_forecast_id, portfolio_note, created_at.

`security_events`: event_id, source_id, shock_id null, detector, quarantined_text, reason, created_at.

`audit_events`: event_id, at, actor (`ingestion`, `verifier`, `orchestrator`, `forecast`, `risk`, `shock`, `user`), action, entity_type, entity_id, detail_json. Insert only.

## 6. Data flow

```mermaid
flowchart TD
  cfg[Settings and universe] --> ing[Ingestion run]
  ing --> yf[YFinanceProvider]
  ing --> news[GDELT and RBI providers]
  ing --> opt[Upstox, NSE filings, social]
  yf --> raw[Raw payload files]
  news --> raw
  opt -->|unavailable record| audit[Audit log]
  raw --> val[OHLCV and document validation]
  val --> db[(SQLite)]
  val --> issues[Data-quality issues]
  db --> ev[Evidence extraction and BM25]
  db --> feat[Point-in-time features]
  feat --> model[Expanding-window logistic regression]
  model --> fc[Experimental or withheld forecast]
  ev --> agents[Five agents, fixed order]
  agents --> ver[Claim verifier]
  ver --> thesis[Thesis and debate transcript]
  fc --> thesis
  db --> risk[Risk engine]
  risk --> paper[Paper account]
  thesis --> shock[Shock lab]
  fc --> shock
  paper --> shock
  shock --> audit
  thesis --> ui[Streamlit pages]
  fc --> ui
  paper --> ui
  db --> ui
```

1. Settings load the universe, benchmark, horizon, and risk limits. Blank Upstox and LLM variables become unavailable providers, not defaults guessed from the machine.
2. Ingestion requests daily history for each configured symbol and for `^NSEI`. The raw JSON is saved. Valid bars are upserted. `TATAMOTORS.NS` produces a `symbol_unavailable` issue for as long as the provider returns 404. Incremental refresh overlaps the last five stored sessions and upserts.
3. Quality checks compare each symbol's session set with the benchmark's session set, reject inconsistent OHLC, and leave nulls as nulls.
4. News and RBI documents are stored as sources. NSE filings and social stay status records until those ports have a working, permitted source.
5. Evidence rows are cut from stored documents and from price rows (the passage for a bar is the stored decimal fields and the session date). BM25 indexes passages for the evidence explorer.
6. Features and labels are built under the point-in-time rule. The model artifact and metrics are stored. The forecast row points at the snapshot and the model version.
7. The orchestrator runs the five roles, then the verifier. The UI reads the thesis, the claim statuses, and the forecast label.
8. Paper orders are evaluated against stored bars and the configured limits. Rejected orders remain in `risk_checks` and do not change positions.
9. Shock runs are explicit user actions. They read the same services and append a comparison row.

## 7. UI binding

Streamlit pages call services and render their results.

| Page | Reads | Shows when data is missing |
|---|---|---|
| Market Overview | instruments, latest price_bars, ingestion_runs, provider status | The unavailable symbol, freshness, and the provider name. No synthetic last price. |
| Research Desk | research_runs, agent_outputs, theses | "Language model unavailable" when agents returned that status. Price summary still renders. |
| Evidence Explorer | evidence, claims, sources | Empty state until ingestion has written rows. |
| Forecast Lab | forecasts, model_versions, forecast_outcomes | Withheld reason, or experimental metrics. No hand-written probability. |
| Paper Portfolio | accounts, positions, snapshots, risk_checks | Sector check `not_evaluated` when sector is null. |
| Market Shock Lab | shock_runs, security_events | Blocked scenario when the RBI document was not retrieved. |

Charts use Plotly from stored series and stored out-of-fold predictions only.

## 8. Testing boundary

Unit tests for market validation, the Groq client, and the evidence layer use temporary SQLite databases and labelled synthetic fixtures. Evidence tests mock Groq and do not download filings or news. The point-in-time split, injection quarantine, and risk-limit tests are still ahead.

Integration tests, marked and skipped by default, hit Yahoo, GDELT, and RBI and assert that a short recent window can be stored and that `TATAMOTORS.NS` is recorded as unavailable.

## 9. Evidence layer as built

Document ingestion writes to the same SQLite file as market data. `company_id` is the ticker, for example `RELIANCE.NS`. A failed extraction stores a `documents` row with `extraction_status=failed` and writes no evidence. Chunks do not cross pages. Every passage keeps its document id, page number when the extractor produced one, and section when a heading was detected.

Claim status is computed in Python. Groq may only propose evidence ids from the passages that retrieval already returned. An id outside that set is dropped. A Groq timeout, API error, or invalid JSON becomes `INSUFFICIENT_EVIDENCE` with empty id lists. A passage that only shares a company name is not support. No production filings, news, or RBI pages were ingested.

Research agents, the forecast model, the paper portfolio, and the Streamlit UI are not built.
