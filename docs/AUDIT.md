# Signal Desk audit — 2026-12-09

This note records what the code did on this machine. It is not a score.

## Suite

`.\.venv\Scripts\python.exe -m pytest tests/unit -q` finished with 74 passed and 1 skipped. The skip is the live Groq test, which stays off unless `SIGNAL_DESK_RUN_GROQ_LIVE=1`. Unit tests mock Groq and do not spend credits.

`GROQ_API_KEY` and `LLM_MODEL` are unset. The Research Desk shows `Set GROQ_API_KEY and LLM_MODEL. No research text was generated.` The sidebar shows `Model: not configured` and does not show a key. A second research call while one is marked running returns `already_running`.

The only language-model dependency in `requirements.txt` is the official `groq` package. Calls go through `src/llm/client.py`.

## Market data

`data/database/signal_desk.sqlite` has 1,235 daily bars for each of 14 equities and 1,234 bars for `^NSEI`, latest session 2026-12-09. `TATAMOTORS.NS` has no stored bars. The Market Overview page reads those rows. A session older than five days is labelled stale.

## Forecast

Target: probability that the stock's next 20 sessions outperform `^NSEI`. Features at date t use prices on or before t. The split is chronological, with training and validation labels ending before the next window starts.

One RELIANCE.NS forecast is the latest stored row:

- Prediction date 2026-12-09.
- Model: logistic regression, calibration `none`.
- Training window 2022-03-08 to 2026-05-18. 1,031 training rows, 40 validation rows, 40 test rows.
- Probability 0.485906.
- Test Brier score 0.290935. Baseline logistic test Brier score is the same number, because calibration was not selected.
- Test log loss 0.780295.
- Test ROC AUC 0.295739. Test precision 0.384615. Test recall 0.263158.
- Three sessions were dropped for incomplete features.
- Gradient boosting was fit because the training window had more than 500 rows. It did not win the selection Brier score.

An earlier fit the same evening selected isotonic regression on a validation split of about 28 rows. Its test Brier score was 0.452786 and its test log loss was 4.273804. That calibrator is no longer chosen when the calibration sample has fewer than 100 rows. The later row is the one the Forecast Lab reads. Neither result is evidence of useful predictive skill. A Brier score near 0.29 on this test window is not better than a cautious reading of a coin flip, and the ROC AUC is below 0.5.

## Evidence and citations

The evidence tables exist. No production filing, news article, or RBI page has been ingested, so the Evidence Explorer correctly says that no passage matches. Citation checks in the unit tests reject missing ids, wrong companies, wrong pages, fabricated quotes, and company-name-only overlap. Unsupported claims stay out of `verified_claims`.

## Trust and shock lab

Synthetic tests cover a fake announcement, a fake fraud allegation, prompt injection, repeated copies of one article, an outdated figure, contradictory numbers, and a document that calls itself an official filing. Copies that share a body count as one source. An unverified allegation is not marked false. A quarantined instruction is removed from the text the agents see, and the original text is kept.

The dashboard shock run for the synthetic fraud allegation completed with `Chief Research Officer unavailable: not_configured.` It did not invent a thesis. The page labels that scenario as synthetic test data. The live RBI fetcher can download `https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx` and a linked press release. That live path was not the scenario exercised in the browser.

## Portfolio

The paper account on the dashboard is ₹100,000 cash and no holdings. No broker is connected. Unit tests reject insufficient cash, a position above 10%, a sector above 25%, a cash balance below 20%, a drawdown at or above 10%, a stale price, an unknown ticker, and a missing sector (`sector_not_evaluated`). A mocked Groq reply cannot change the cash balance or overturn a rejection. Sharpe uses the configured annual risk-free rate, default 0, because no risk-free series was ingested. Sector labels on `instruments` are still null, so a buy without a supplied sector does not pass.

## What remains weak

The forecast does not beat a simple reading of the test window. Research narratives cannot be generated until a Groq key and model id are set. Production documents have not been ingested. The 25% sector rule cannot be evaluated from stored instrument metadata. Three shock examples are not a claim of general resistance to manipulation.
