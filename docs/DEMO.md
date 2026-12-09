# Signal Desk — Demo script

Timed walkthrough for a local demo. Do not invent scores or market reactions during the talk-through.

## Prerequisites

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set GROQ_API_KEY and LLM_MODEL in .env (model must be available on your Groq account)
python scripts/download_market_data.py
python scripts/seed_demo_evidence.py
streamlit run streamlit_app.py
```

Open http://localhost:8501

Notes:

- Orchestration is a fixed Python pipeline, not LangGraph.
- Demo evidence under `demo/evidence/` is labelled synthetic. It is not a live exchange filing.
- `TATAMOTORS.NS` may show as unavailable on Yahoo; that is expected and visible in the catalogue.
- Upstox stays optional. Blank credentials keep the app on historical Yahoo bars.

## Walkthrough (about 10–12 minutes)

### 1. Market Overview (1 min)

- Confirm the universe lists latest closes and session dates.
- Point out freshness / age days. Incomplete Yahoo sessions with null closes are skipped in favour of the last priced bar.

### 2. Evidence Explorer (1–2 min)

- Search `revenue` or `margin`.
- Filter to `RELIANCE.NS` or `TCS.NS`.
- Open a DEMO-titled passage and show source title, date, and page/section metadata.
- State clearly: these passages are seeded synthetic demo documents.
- Scroll to **Citation faithfulness**: labelled-set validity, supported precision/recall, and the naive ablation gap.

### 3. Research Desk (3–4 min)

- Select `RELIANCE.NS` (or another ticker with demo evidence).
- Start research. Wait for the five-agent run.
- Show CRO synthesis, bull/bear cases, disagreements, verified vs unverified claims, and evidence ids.
- If Groq is misconfigured, the page shows an honest error and does not fabricate analysis.

### 4. Forecast Lab (2 min)

- Select `RELIANCE.NS`.
- Click **Fit model**.
- Show the ML probability of outperforming `^NSEI` over 20 sessions.
- Show test Brier vs base-rate Brier, bootstrap CI, feature attribution, and the Plotly calibration chart.
- Emphasise: the probability comes from scikit-learn, not Groq. Call out honesty when the model does not beat base rate.

### 5. Paper Portfolio (2 min)

- Place a small buy (for example quantity `5` on `RELIANCE.NS`) with the pre-filled sector.
- Show acceptance, cash change, and holdings.
- Submit an oversized quantity to force a risk rejection (`position_limit`, `cash_reserve`, or similar).
- Show the rejection reason and the recent transactions / rejections tables.
- Remind the audience: no broker, no real orders.

### 6. Market Shock Lab (2–3 min)

- Run **Synthetic fraud allegation** and show that uncertainty is preserved and no automatic sale fires.
- Run **Synthetic poisoned document** and show quarantine / injection resistance.
- Optionally run **Real RBI policy release**. If the network fetch is blocked, the scenario reports that honestly.

## After the demo

- Do not claim hackathon scores without the evaluation report.
- Limitations to mention if asked: Yahoo historical (not live ticks), demo evidence is synthetic, TATAMOTORS may be unavailable, Upstox optional, fixed orchestrator instead of LangGraph.
