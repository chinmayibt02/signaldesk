# Signal Desk — Assumptions

Decisions made in Phase 0 so implementation can start without inventing data or credentials. Each item says what was observed and what the build will do about it.

## Product source

The requirements text is `docs/prd.docx`. The workspace has no `docs/PRD.md`. This design follows the docx.

## Runtime

The project targets CPython 3.11+ and will be developed on the inspected interpreter, CPython 3.13.12 at `C:\Users\v\miniconda3\python.exe`. Two other interpreters are installed (CPython 3.13.7 and 3.10). Commands and the virtual environment must use the Miniconda 3.13.12 binary so packages do not land on a different install.

User-site imports are enabled, and several libraries already load from `%APPDATA%\Python\Python313\site-packages` while PyMuPDF loads from Miniconda. The first implementation step creates `.venv` and installs `requirements.txt` there. That also contains the certifi upgrade that yfinance 1.8.0 pulls in, so the upgrade does not rewrite the user site.

## Credentials

No Upstox or Groq credentials were set in the process, user, or machine environment on the last check, and the workspace has no `.env`. Blank values stay blank. The app does not read keys from another project.

## Language model

Groq is the only language-model provider. `requirements.txt` pins the official `groq` SDK and does not depend on OpenAI, Gemini, or Anthropic. The only client is `src/llm/client.py`. It authenticates with `GROQ_API_KEY`, selects the model with `LLM_MODEL`, and expects `LLM_PROVIDER=groq`.

`GROQ_API_KEY` and `LLM_MODEL` are unset, so narrative calls return `not_configured` and no generated text. Price summaries, forecasts, risk checks, citation checks, and ingestion do not call the model.

Structured replies are validated with Pydantic. A schema match does not make a sentence true. The client does not send tool calls in the same request as a response format. If the configured model rejects JSON Schema mode, the client retries once in JSON object mode and still validates. Transport failures, authentication failures, and invalid JSON stay errors. They are not replaced with a written answer.

LangGraph is not used. The debate order remains fixed Python. Model output cannot set claim status, the forecast probability, or order acceptance.

Document classification calls Groq only when the keyword rules tie or miss. Claim assessment calls Groq only to point at evidence ids that retrieval already supplied. Both calls go through `src/llm/client.py`. If the call fails or the ids do not survive citation checks, the result is `INSUFFICIENT_EVIDENCE` or `other`, not a supported claim and not a guessed document type.

## Market data

Yahoo Finance is the historical provider. The Phase 0 probe reached `query1.finance.yahoo.com` and `query2.finance.yahoo.com` and received daily INR bars for the Nifty 50 and for 14 of the 15 configured equities.

`yfinance` 1.8.x is the client library, chosen because a dry-run resolved it on this interpreter and because the 1.x line uses `curl_cffi`. It was not installed in Phase 0.

Yahoo series are stored as `historical` bars. Quote snapshots from the same source are `delayed`. `live` is unused until Upstox credentials exist and a response includes an exchange timestamp.

The default universe remains the PRD list, including `TATAMOTORS.NS`, which returned HTTP 404. Ingestion records `symbol_unavailable`. It does not rewrite the symbol to `TMPV.NS` or `TMCV.NS`. Those two listings did respond (`TMPV.NS` with about five years of adjusted bars under the name Tata Motors Passenger Vehicles; `TMCV.NS` with 266 sessions under the name Tata Motors Limited). Adding either is a configuration change, not a silent fallback.

`^NSEI` is the benchmark and is available. One timestamp in the five-year probe had a null close and a null adjusted close. That session is stored and then excluded from returns. It is not imputed.

The relative-return label uses adjusted-close simple returns over 20 trading sessions. `^NSEI` on Yahoo is the Nifty 50 price index, not the official total-return index. The forecast lab will say that. A total-return series is not assumed to exist.

Session gaps are measured against stored benchmark dates. A separate NSE holiday calendar is not assumed.

Adjusted close means Yahoo's chart `adjclose`, including the splits and dividends Yahoo applied. The method name stored on each bar is `yahoo_chart_adjclose`.

## Fundamentals, news, macro, social

NSE's public site returned HTTP 403. This phase did not call NSE, GDELT, or RBI, and it did not store production filings or news. Local PDF, TXT, and HTML files, plus an RSS document or feed body, can be ingested. A failed extraction is recorded and does not become evidence.

GDELT DOC 2.0 responded to a one-article probe. It is still the intended news provider. A headline alone is not support for a claim.

The RBI site responded. It is the intended macro provider for policy and press material. Scenario A still needs a document this provider actually retrieved. Keyword rules classify a local file as `macro` when the text contains phrases such as "reserve bank of india" or "repo rate".

No social feed with terms that allow this product was identified. Social analysis stays unavailable. Sentiment is not synthesised.

Sector labels are unknown. The 25% sector limit is implemented and returns `not_evaluated` while any holding has a null sector. A sector map will be added only with a source id.

## Forecasting

The first model is scikit-learn logistic regression, which is already installed (1.7.1). Random forest is a comparison model behind the same training procedure, fit only when the baseline run has completed. Gradient boosting is out of scope for P0.

Minimum training size is 252 labelled sessions. Validation is an expanding window with a 20-session test block. Seed 42 applies to the forest. A probability is withheld until at least one walk-forward fold has produced a Brier score and a log loss. Displayed forecasts are labelled `experimental` for this hackathon build even after metrics exist. There is no accuracy threshold that promotes them to a production claim.

Features are the price and volume set in the data dictionary, plus financial or news features only when a publication timestamp precedes the prediction session. The LLM does not supply the probability.

## Portfolio

Starting capital is ₹100,000. Limits are 10% per name, 25% per sector, 20% minimum cash, and a 10% drawdown alert. These are the PRD's prototype settings. Orders that breach a limit are rejected and logged. The drawdown alert blocks new buys. Valuation uses a stored price and its timestamp. No broker order is ever created.

## Trust and shock tests

Retrieved pages and fixture files are data. The injection scanner quarantines instruction-shaped spans before any agent sees the text.

Shock fixtures for the fake allegation and the poisoned document will be written during implementation as clearly labelled test files. They are not market datasets, and extracted fixture numbers do not enter `financial_facts`.

An unverified claim stays unverified. It is marked contradicted only when stored evidence contradicts it.

## Storage and UI

SQLite is the system of record. Raw JSON and optional CSV exports are reproductions of a run. Parquet and pyarrow are not required.

Streamlit is the interface. Pages render service output. They do not contain a second copy of the risk rules or the forecast math.

The workspace is not a git repository. `.gitignore` is in place for when the repository is created. Phase 0 did not run `git init`.

## Open points that block a specific feature

| Point | What remains possible | What stays blocked |
|---|---|---|
| Groq is the provider, but `GROQ_API_KEY` and `LLM_MODEL` are unset | Market overview, forecast lab, portfolio, verifier, shock tests B and C | Bull/bear narratives and the CRO essay |
| `TATAMOTORS.NS` 404 | The other 14 names and the benchmark | A five-year history under the old symbol, until the config is edited |
| NSE 403 | Research from prices, news, and RBI text | Filing-backed fundamental facts |
| No sector source | Position, cash, and drawdown limits | A passed sector-exposure check |
| No Upstox credentials | Historical and delayed Yahoo data | Live quotes and sockets |
| No permitted social feed | The rest of the desk | Social sentiment and hype metrics |
| Nifty price index, not total return | A documented relative-return forecast | A claim of official total-return alpha |
