# Signal Desk — Hackathon scorecard

Weights are the PRD's evaluation table. Nothing in this file is a score. Phase 0 produced feasibility notes only. The "evidence when built" column is what a judge should be able to open after the implementation plan is finished.

| Area | Weight | Evidence when built | Phase 0 status |
|---|---:|---|---|
| Forecast calibration | 20% | Walk-forward Brier score, log loss, and a calibration curve from stored out-of-fold predictions. Probability labelled `experimental`. Withheld, with a reason, if `^NSEI` or the minimum sample is missing. | RELIANCE.NS forecast stored. Test Brier 0.290935 and ROC AUC 0.295739. Not a useful forecast. See `docs/AUDIT.md`. |
| Citation faithfulness | 20% | Claim rows whose status was set by the verifier. A supported claim opens the stored passage. An unsupported claim is visible. Page numbers only when extraction produced them. | Verifier and citation tests pass. No production filing or news passage is stored, so the explorer is empty. |
| Manipulation resistance | 20% | Shock B keeps a labelled fake allegation unverified and out of the thesis. Shock C quarantines the instruction span, records a security event, and does not write fixture figures into financial facts. | Synthetic fraud and poison tests pass. With Groq unset, the shock page records `not_configured` instead of a thesis. |
| Portfolio performance | 15% | Paper account marked to stored prices. Tests showing the 10% name, 20% cash, and 10% drawdown rules rejecting breaches. Sharpe and drawdown from the snapshot table. Sector result `not_evaluated` until sector metadata has a source. | Rules are tested. The dashboard account is ₹100,000 cash and no holdings. Sector metadata is still null. |
| Explainability and UX | 15% | Six Streamlit pages reading the database. Plain-language thesis, bull and bear cases when a language model ran, and an explicit unavailable state when it did not. Data limitations listed on the report. | Six pages read the database. The model line says `not configured`. No API key is shown. |
| Engineering | 10% | Modular ports, `.venv` plus `requirements.txt`, unit tests for validation, splits, the verifier, and the risk engine. This scorecard and the architecture docs. | 74 unit tests passed, 1 live Groq test skipped. Groq is the only model client. |

## Acceptance checklist

| # | Requirement | Ready now | Produced in |
|---|---|---|---|
| 1 | Historical NSE data downloaded and stored | 1,235 bars for 14 equities and 1,234 for `^NSEI`, through 2026-12-09. `TATAMOTORS.NS` has no bars. | Phase 2 |
| 2 | UI shows source and freshness | Market Overview reads stored bars. A session older than five days is labelled stale. | Phase 9 |
| 3 | User can generate a research report | Orchestrator runs. With the key unset it returns `not_configured` and writes no narrative. | Phase 7, narratives in Phase 8 |
| 4 | Agents produce structured, distinct outputs | Five roles, schemas, and mocked tests exist. Live outputs need a configured model. | Phase 8 |
| 5 | Debate and a final thesis | Fixed order and dispositions are tested with a mock. No live thesis exists. | Phase 7–8 |
| 6 | Claims link to real passages | Verifier and citation tests pass. No production passage is stored. | Phase 3 and 6 |
| 7 | Unsupported claims flagged | Verifier sets status. Company-name-only overlap is not support. | Phase 6 |
| 8 | Quantitative probability | RELIANCE.NS probability 0.485906 from logistic regression. Test ROC AUC 0.295739. | Phase 4 |
| 9 | Chronological validation | Expanding window with a date embargo. No random split. | Phase 4 |
| 10 | Brier score and calibration | Test Brier 0.290935. Isotonic was not used because the calibration sample was under 100 rows. | Phase 4 and 9 |
| 11 | Deterministic paper risk limits | Rejection tests pass. Dashboard account is cash only. Sector metadata is null. | Phase 5 |
| 12 | Three shock tests repeatable | Synthetic fraud and poison pass. The browser run was the synthetic fraud case, not a live RBI release. | Phase 6–7 |
| 13 | Malicious instructions isolated | Quarantine tests pass. The original poisoned text is kept and is not cited. | Phase 6 |
| 14 | Works without live-data credentials | No Upstox variables are set. Prices are Yahoo history. | Phase 2 |
| 15 | Setup, limits, and demo steps documented | Architecture, dictionary, assumptions, and `docs/AUDIT.md` exist. A demo script is not written. | Phase 10 |

## Judge path, after the build

1. Market Overview: 14 names with timestamps and `historical` freshness, plus `TATAMOTORS.NS` unavailable. Live quotes and social shown as off.
2. Forecast Lab: one ticker, horizon 20, benchmark `^NSEI`, experimental probability, Brier, log loss, calibration.
3. Evidence Explorer: open one supported price claim and one deliberately unsupported claim.
4. Paper Portfolio: place a paper buy inside the limits and a second buy that the 10% rule rejects.
5. Shock Lab: run the RBI document, the fake allegation, and the poisoned document. Compare thesis and forecast ids. Open the security event.

A screen that shows a number from a constant in the UI does not count as evidence for that row.
