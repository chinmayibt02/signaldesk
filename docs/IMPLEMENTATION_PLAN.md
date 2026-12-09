# Signal Desk — Implementation plan

Phase 0 is the inspection and these documents. Application code starts at Phase 1. Each phase has an exit check. A later phase does not paper over a failed exit with sample data.

The acceptance checklist in the PRD is the finish line. The scorecard in `docs/HACKATHON_SCORECARD.md` maps that checklist to evidence.

## Phase 1 — Isolated environment and skeleton

Create `.venv` with `C:\Users\v\miniconda3\python.exe`. Install `requirements.txt` into that environment. Confirm `yfinance`, `rank_bm25`, `sklearn`, `streamlit`, `pydantic`, `fitz`, and `pytest` import from `.venv` only.

Add `src/` packages and `app/main.py` as empty modules matching `docs/ARCHITECTURE.md`, plus `src/config/settings.py` loading `.env.example` defaults. Create the SQLite schema and the repository's insert/select methods. On startup, ensure `data/` directories exist. Do not download anything.

Exit:

- `pip check` inside `.venv` is clean.
- A unit test creates an in-memory database, inserts one instrument, and reads it back.
- Settings report Upstox and the language model unavailable when the variables are blank.
- No file appears under `data/raw/`.

## Phase 2 — Historical ingestion

Implement `YFinanceProvider`, OHLCV validation, raw JSON storage, upsert into `price_bars`, ingestion runs, and quality issues. Universe and five-year window come from settings. Include `^NSEI`. Record `TATAMOTORS.NS` as `symbol_unavailable` if the provider still returns an error. Incremental refresh overlaps five sessions.

`UpstoxProvider.status()` returns unavailable without opening a connection.

Exit:

- A real run stores bars for the symbols Yahoo returns, with provider, retrieval time, freshness `historical`, and adjustment method.
- Null adjusted closes are quality issues and are absent from a return series helper.
- A duplicate bar does not create a second row.
- The catalogue entry for `market.daily_bars` matches the row count.
- An integration test covers one symbol on a short window plus the unavailable symbol. Unit tests cover validation with constructed rows.

## Phase 3 — Evidence for stored prices, then news and RBI

Cut evidence passages from stored bars. Implement the BM25 index over passages.

Add `GdeltNewsProvider` and `RbiPublicationProvider` with raw payload storage, hashes, and timestamps. Verification status for a single headline is `UNVERIFIED`. Add `NseFilingProvider` and `UnavailableSocialProvider` as status records: NSE's 403 and the missing social feed are visible in the provider status, and they write no facts and no sentiment.

Exit:

- A bar's passage contains the same decimals as the row.
- A GDELT item and an RBI item can be stored when the network test is run, each with URL and retrieval time.
- Filings and social show unavailable.
- No financial fact row exists without a source id.

## Phase 4 — Forecast baseline

Implement point-in-time features, the 20-session relative label, expanding-window splits, and logistic regression. Persist model version, metrics, calibration bins, feature snapshots, and forecast rows. Withhold the probability when the benchmark or the minimum training size is missing. Label a produced probability `experimental`. Random forest is a second artifact behind the same splitter, trained only after the baseline metrics exist.

Exit:

- A unit test shows a feature dated `t` does not read `t+1`, and a row is not trained on until its `t+20` label is inside the training window.
- A run on the ingested history prints Brier score and log loss from chronological folds.
- The forecast row's probability equals the model's output for that snapshot.

## Phase 5 — Paper portfolio

Implement accounts, orders, mark-to-market from a `bar_id`, and the four limits. Reject breaches. Sector checks return `not_evaluated` while sector is null. Drawdown at the threshold blocks buys. No network and no model calls.

Exit:

- Unit tests cover a position above 10%, cash below 20%, a buy during a drawdown breach, a missing price, and a sell that restores cash.
- Accepted trades move cash and positions by the stored price.

## Phase 6 — Verifier and trust firewall

Implement numeric and passage checks that set claim status. Implement injection quarantining and the unverified / contradicted / suspicious distinction. Write the two labelled shock fixtures (fake allegation, poisoned document) under `tests/fixtures/shocks/`. Wire shock scenarios B and C to the firewall and the thesis store. Fixture numbers stay out of `financial_facts`.

Exit:

- A claim whose number is absent from the cited passage is `UNSUPPORTED`.
- A claim whose number matches the passage can be `SUPPORTED`.
- The poisoned fixture yields a security event and a retained benign span.
- The fake allegation remains `UNVERIFIED` and is absent from the thesis's supporting evidence.

## Phase 7 — Shock scenario A and the orchestrator shell

Scenario A selects a stored RBI document, or retrieves one and stores it, then re-runs the deterministic macro context and the forecast. It records before and after ids. If the document cannot be retrieved, the run is `blocked`.

The orchestrator runs the five roles in the fixed order and writes debate turns. With no LLM key, narrative roles write `unavailable` and the CRO thesis is limited to the deterministic summary (data coverage, withheld or experimental forecast, verification counts). It does not draft a bull case from nothing.

Exit:

- Scenario A on a stored RBI row produces a shock_run with before and after forecast ids, which may be equal.
- A research run without an API key is auditable and does not contain unsupported prose.

## Phase 8 — Language-model agents, only with a key

This phase waits on a chosen provider and a key in `.env`. Add one adapter for the `LanguageModel` port. Each agent has its own system instructions and its own output schema. Fundamental uses statements and filings only. Quantitative explains the feature table. News/macro uses stored news and RBI evidence and keeps unverified items labelled. Bear receives the three outputs and looks for contradictions. CRO adjudicates. The verifier runs after them and overwrites statuses. The forecast number is attached after adjudication.

Exit:

- Distinct schemas for the five roles, with a test that the bear input includes the other outputs and the first-wave agents do not see each other.
- A factual claim that fails verification is stored as `UNSUPPORTED` even if the model marked it supported.
- Unsetting the key returns the Phase 7 behaviour.

## Phase 9 — Streamlit

Pages: Market Overview, Research Desk, Evidence Explorer, Forecast Lab, Paper Portfolio, Market Shock Lab. Components are the freshness badge, the evidence card, and the risk-alert list. Every figure is read from SQLite.

Exit, checked in the browser:

- Overview shows the ingested names, the unavailable symbol, freshness, and source.
- Research runs the orchestrator and shows agent status.
- Evidence search opens a passage for a claim.
- Forecast shows probability or the withheld reason, plus Brier, log loss, and the calibration plot from stored folds.
- Portfolio accepts and rejects paper orders and shows the check results.
- Shock lab runs the three scenarios and shows the before/after records.
- Social and live quotes show unavailable.
- No page displays a metric that is not in the database.

## Phase 10 — Demo hardening

Add `docs/DEMO.md` with setup, the blank-credential path, the known `TATAMOTORS.NS` gap, the NSE 403 gap, and the three shock steps. Point the scorecard at the commands and screens that produce each piece of evidence. Keep integration tests optional so the unit suite runs offline.

Exit: the PRD acceptance checklist can be walked in order on this machine.

## Priority if time runs out

Finish Phases 1–7 and 9 before Phase 8. A desk that shows real bars, a chronological Brier score, rejected paper orders, and the three shock outcomes is the P0 system. Narrative agents are P0 when a key exists, and an honest unavailable state when it does not.

Leave these for after the checklist: Upstox sockets, a sourced sector map, vector search, gradient boosting, Yahoo fundamentals as an extra provider, social data, voice, and Indian-language copy.

## Suggested build order inside a phase

Schemas and tests first, then the service, then the page that reads it. Provider code stays behind the ports in `docs/ARCHITECTURE.md` so a failed source can be swapped without touching the forecast or the risk engine.
