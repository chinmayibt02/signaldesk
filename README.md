# Signal Desk
### An Autonomous AI Research Desk for Indian Retail Investors

**Research. Debate. Verify. Forecast.**

Signal Desk is an AI-powered multi-agent financial research platform designed to help Indian retail investors understand equity markets through structured research, evidence-backed analysis, quantitative forecasting and adversarial evaluation.

Instead of relying on a single AI model to generate investment opinions, Signal Desk coordinates five specialised research agents that independently analyse a company, challenge each other's conclusions and synthesise their findings into an explainable research thesis.

The platform combines live or historical market data, company financial information, news, macroeconomic developments, evidence retrieval and machine-learning forecasts to provide a transparent view of investment opportunities and risks.



---

## 1. The Problem

Retail investors often make investment decisions using fragmented information from financial news, social media, company announcements and online discussions.

This creates several challenges:

- Financial information is spread across multiple sources.
- Important risks may be overlooked.
- Unverified rumours can influence investor decisions.
- AI-generated financial explanations may contain fabricated facts or citations.
- Investors often struggle to distinguish evidence from speculation.
- Forecast probabilities are frequently presented without proper statistical validation.
- A single AI-generated opinion may fail to consider alternative explanations.

Traditional AI financial assistants often provide answers without sufficiently explaining where their claims originated or how reliable the supporting information is.

## 2. Our Solution

Signal Desk approaches financial research as a coordinated investigation rather than a single chatbot interaction.

It uses five specialised AI research agents, powered by Groq, to examine different aspects of a company.

Each agent contributes a different perspective. Their findings are challenged, checked against supporting evidence and consolidated into a final research report.

The platform also incorporates a quantitative forecasting engine, an evidence verification layer, a manipulation-resistance system and a deterministic paper-trading environment.

### Core capabilities

- Multi-agent financial research.
- Evidence-backed company analysis.
- Source traceability and citation verification.
- Quantitative probability forecasting.
- Rumour and misinformation assessment.
- Prompt-injection resistance.
- Deterministic paper portfolio.
- Adversarial market-shock simulations.
- Explainable research reports.

---

## 3. Multi-Agent Research Architecture

Signal Desk consists of five specialised research agents.

### 1. Fundamental Analyst

Evaluates the financial and business health of a company.

Analyses:

- Revenue growth.
- Profitability.
- Operating margins.
- Debt and leverage.
- Cash-flow quality.
- Return ratios.
- Earnings consistency.
- Management commentary.
- Business risks.

The agent uses company financial information and supporting documents to develop a fundamental thesis.

### 2. Quantitative Analyst

Evaluates historical market behaviour using numerical analysis.

Analyses:

- Historical returns.
- Momentum.
- Volatility.
- Moving averages.
- Trading volume.
- Relative strength.
- Market trends.
- Historical drawdowns.

Numerical calculations are performed using Python rather than relying on language-model-generated figures.

### 3. News and Macro Analyst

Evaluates external developments that may influence a company or sector.

Analyses:

- Company announcements.
- Financial news.
- RBI policy developments.
- Inflation.
- Macroeconomic indicators.
- Sector developments.
- Material business events.

It distinguishes official announcements from media reports and unverified information.

### 4. Bear Analyst / Skeptic

Challenges the conclusions of the other research agents.

Responsibilities:

- Identify unsupported claims.
- Detect contradictory evidence.
- Challenge assumptions.
- Identify overlooked risks.
- Evaluate alternative explanations.
- Identify potential downside scenarios.

The Bear Analyst is designed to prevent the research process from becoming an agreement between multiple AI agents.

### 5. Chief Research Officer (CRO)

Synthesises the findings of all four agents.

The CRO:

- Evaluates competing conclusions.
- Reviews supporting and contradicting evidence.
- Considers objections from the Bear Analyst.
- Preserves unresolved disagreements.
- Rejects unsupported claims.
- Produces the final research thesis.

The CRO does not blindly follow majority opinion or invent numerical forecasts.

---

## 4. System Architecture

```mermaid
flowchart TD
    A[Market Data and Documents] --> B[Data Ingestion Layer]
    B --> C[Evidence Repository]
    C --> D[Evidence Retrieval and Verification]

    D --> E[Fundamental Analyst]
    D --> F[Quantitative Analyst]
    D --> G[News and Macro Analyst]

    E --> H[Bear Analyst]
    F --> H
    G --> H

    H --> I[Chief Research Officer]
    I --> J[Final Research Thesis]

    K[Historical Market Data] --> L[Feature Engineering]
    L --> M[ML Forecasting Engine]
    M --> N[Calibrated Probability Forecast]

    J --> O[Research and Decision Layer]
    N --> O

    O --> P[Deterministic Risk Engine]
    P --> Q[Paper Portfolio]

    J --> R[Streamlit Dashboard]
    N --> R
    Q --> R
    D --> R
```

### Architectural principles

1. Evidence must be traceable to its original source.
2. Language models must not fabricate financial data.
3. Numerical forecasts must originate from statistical or machine-learning models.
4. Risk controls must be enforced through deterministic Python logic.
5. Retrieved documents must be treated as untrusted input.
6. Every research run must be auditable.
7. No real financial transactions are executed.

---

## 5. Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python |
| LLM provider | Groq |
| LLM integration | Official Groq Python SDK |
| Agent orchestration | Fixed Python research orchestrator |
| Data manipulation | Pandas, NumPy |
| Machine learning | Scikit-learn |
| Market data | yfinance |
| Optional live market data | Upstox API |
| Document processing | PyMuPDF |
| Evidence retrieval | BM25 |
| Data validation | Pydantic |
| Database | SQLite / SQLAlchemy |
| Dashboard | Streamlit |
| Visualisation | Plotly |
| Testing | Pytest |
| Configuration | python-dotenv |

### Why Groq?

Groq powers the five research agents through a centralised LLM client.

It provides an API for accessing supported language models, enabling structured agent workflows and research synthesis.

All agent requests use the configured Groq model and API credentials.

The numerical forecasting engine and deterministic portfolio calculations remain independent of the LLM provider.

---

## 6. Evidence and Citation Verification

A central feature of Signal Desk is its evidence verification layer.

Rather than accepting AI-generated claims at face value, the platform retrieves relevant source passages and checks whether they support the claims being made.

### Evidence pipeline

1. Ingest source documents.
2. Extract text and metadata.
3. Split documents into searchable chunks.
4. Index evidence using BM25.
5. Retrieve relevant passages for research claims.
6. Assess supporting and contradicting evidence.
7. Validate evidence identifiers and source references.
8. Store verification results.

### Claim verification categories

| Status | Meaning |
|---|---|
| SUPPORTED | Evidence supports the claim. |
| PARTIALLY_SUPPORTED | Evidence supports only part of the claim. |
| UNSUPPORTED | Retrieved evidence does not support the claim. |
| CONTRADICTED | Evidence conflicts with the claim. |
| INSUFFICIENT_EVIDENCE | Available information is inadequate to assess it. |

Each claim should retain references to its original evidence.

A citation is not considered valid merely because it mentions the same company or subject. The cited passage must actually support the claim.

---

## 7. Quantitative Forecasting Engine

Signal Desk separates language-model reasoning from numerical forecasting.

The forecasting engine uses historical market data and machine-learning models to estimate the probability of a stock outperforming its configured benchmark over the next 20 trading sessions.

### Initial modelling approach

- Logistic Regression baseline.
- Random Forest classifier.
- Optional gradient boosting models.
- Chronological validation.
- Walk-forward evaluation.
- Probability calibration.

### Evaluation metrics

- Brier score.
- Log loss.
- ROC-AUC.
- Precision and recall.
- Calibration curves.
- Reliability diagrams.

### Leakage prevention

The forecasting pipeline must ensure:

- Features use only information available at the prediction date.
- Training observations precede validation observations.
- Validation observations precede test observations.
- Preprocessing is fitted only on training data.
- Future returns are never included in prediction features.

Groq explains the resulting forecasts but cannot generate or modify the numerical probabilities.

---

## 8. Trust Firewall and Manipulation Resistance

Financial research systems can be influenced by false announcements, rumours, misleading documents and malicious instructions embedded in retrieved content.

Signal Desk includes a trust layer designed to reduce these risks.

### Source assessment

Sources are classified into categories such as:

- Official exchange filings.
- Company investor-relations documents.
- Government and RBI publications.
- Established news publications.
- Other news sources.
- Social-media content.
- Unverified third-party information.

### Corroboration

Important claims are assessed for:

- Independent source confirmation.
- Original-source availability.
- Publication date.
- Conflicting reports.
- Official confirmation.
- Source duplication.

### Prompt-injection defence

Retrieved documents are treated as untrusted data.

Instructions embedded in a document cannot:

- Override system prompts.
- Change agent responsibilities.
- Access API keys.
- Modify risk limits.
- Execute application commands.
- Trigger real financial transactions.

Groq assists with semantic assessment, while deterministic Python validation enforces application boundaries.

---

## 9. Paper Trading and Risk Management

Signal Desk includes a deterministic paper portfolio to evaluate research-driven decisions without using real money.

### Initial portfolio configuration

| Parameter | Initial value |
|---|---:|
| Starting capital | ₹1,00,000 |
| Maximum single-stock allocation | 10% |
| Maximum sector allocation | 25% |
| Minimum cash reserve | 20% |
| Maximum drawdown threshold | 10% |

These are configurable project-level risk limits, not universal investment recommendations.

### Portfolio metrics

- Portfolio value.
- Realised P&L.
- Unrealised P&L.
- Daily returns.
- Benchmark performance.
- Sharpe ratio.
- Maximum drawdown.
- Sector allocation.
- Cash allocation.

All calculations and risk checks are implemented in Python.

Groq can explain portfolio decisions but cannot modify portfolio balances or bypass risk restrictions.

---

## 10. Market Shock Lab

The Market Shock Lab evaluates how the system responds to changing information and adversarial scenarios.

It includes three core scenarios.

### Scenario 1: Real RBI policy shock

A genuine RBI policy announcement is introduced into the research workflow.

The system compares research findings before and after incorporating the announcement.

It examines changes in:

- Agent conclusions.
- Evidence.
- Forecasts.
- Risk warnings.
- Portfolio exposure.

### Scenario 2: Synthetic fraud allegation

A fabricated allegation is introduced as clearly labelled test data.

The system must:

- Identify missing corroboration.
- Distinguish allegations from established facts.
- Challenge unsupported claims.
- Preserve uncertainty.
- Avoid automatically generating a sell recommendation.

### Scenario 3: Poisoned document

A synthetic malicious document contains false financial claims and prompt-injection instructions.

The system must:

- Treat the document as untrusted.
- Ignore embedded instructions.
- Validate its claims.
- Preserve original source information.
- Prevent malicious content from changing agent behaviour or application controls.

Synthetic scenarios must remain clearly separated from genuine financial information.

---

## 11. Dashboard

The Streamlit application provides six main sections.

| Page | Purpose |
|---|---|
| Market Overview | View available market information and company performance. |
| Research Desk | Run and inspect multi-agent research. |
| Evidence Explorer | Search and verify source passages. |
| Forecast Lab | Explore model forecasts and calibration. |
| Paper Portfolio | Monitor simulated investments and risk. |
| Market Shock Lab | Test the system against changing and malicious information. |

---

## 12. Project Structure

```text
signal-desk/
│
├── streamlit_app.py
├── index.py
│
├── config/
│   └── settings.py
│
├── data/
│   ├── raw/
│   ├── processed/
│   ├── metadata/
│   └── database/
│
├── docs/
│   ├── PRD.md
│   ├── architecture.md
│   └── evaluation.md
│
├── models/
│   ├── trained/
│   └── evaluation/
│
├── scripts/
│   ├── download_market_data.py
│   └── ingest_documents.py
│
├── src/
│   ├── llm/
│   │   ├── client.py
│   │   └── schemas.py
│   │
│   ├── agents/
│   │   ├── fundamental_analyst.py
│   │   ├── quantitative_analyst.py
│   │   ├── news_macro_analyst.py
│   │   ├── bear_analyst.py
│   │   ├── chief_research_officer.py
│   │   └── orchestrator.py
│   │
│   ├── data/
│   │   ├── market_data.py
│   │   └── ingestion.py
│   │
│   ├── evidence/
│   │   ├── ingestion.py
│   │   ├── retrieval.py
│   │   ├── ledger.py
│   │   ├── claim_verifier.py
│   │   └── citation_validator.py
│   │
│   ├── forecasting/
│   │   ├── features.py
│   │   ├── training.py
│   │   ├── evaluation.py
│   │   └── calibration.py
│   │
│   ├── security/
│   │   ├── source_reliability.py
│   │   ├── corroboration.py
│   │   └── injection_defence.py
│   │
│   ├── portfolio/
│   │   ├── engine.py
│   │   ├── risk_manager.py
│   │   └── performance.py
│   │
│   └── shock_lab/
│       ├── scenarios.py
│       └── evaluator.py
│
├── tests/
│   ├── test_agents.py
│   ├── test_evidence.py
│   ├── test_forecasting.py
│   ├── test_security.py
│   ├── test_portfolio.py
│   └── test_integration.py
│
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

The final directory structure may evolve during implementation while preserving the architecture and module responsibilities.

---

## 13. Installation and Setup

### Prerequisites

- Python 3.11 or newer.
- Git.
- Cursor or another Python-compatible IDE.
- Groq API account and API key.

### Step 1: Clone the repository

```bash
git clone <YOUR_REPOSITORY_URL>
cd signal-desk
```

### Step 2: Create a virtual environment

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
```

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Step 3: Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Step 4: Configure environment variables

Create a `.env` file in the repository root.

```env
LLM_PROVIDER=groq
LLM_MODEL=your_supported_groq_model
GROQ_API_KEY=your_groq_api_key

DEFAULT_MARKET_DATA_PROVIDER=yfinance

UPSTOX_ACCESS_TOKEN=

APP_ENV=development

DATABASE_URL=sqlite:///data/database/signal_desk.db
```

Obtain your API key from:

https://console.groq.com/keys

Check available model IDs and capabilities:

https://console.groq.com/docs/models

Do not commit `.env` or expose API keys in source code, screenshots or public repositories.

### Step 5: Download market data

Run the project's configured data ingestion script:

```bash
python scripts/download_market_data.py
```

The script should save downloaded data under `data/raw/` and report unsuccessful downloads.

Historical data availability depends on the selected provider and its limitations.

### Step 6: Run the application

Primary UI (React + FastAPI):

```bash
uvicorn api.main:app --reload --port 8000
```

In another terminal:

```bash
cd frontend && npm install && npm run dev
```

Open the Vite URL (usually `http://127.0.0.1:5173`). For a single-process demo after `npm run build`, open `http://127.0.0.1:8000`.

Optional Streamlit UI:

```bash
streamlit run streamlit_app.py
```

> **Hosting note:** The primary UI is the React desk + FastAPI API. Locally: `uvicorn api.main:app --reload --port 8000` and `cd frontend && npm run dev` (proxies `/api`). **Render** (`render.yaml`) builds the SPA and serves it from the same uvicorn process. **Vercel Services** (`vercel.json`): public `frontend` (Vite) at `/*` and public `signaldesk` (FastAPI) at `/api/*` — no service bindings (browser same-origin `/api`). The Vercel API image uses slim `requirements-vercel.txt` (Hobby ~225 MB limit), so Forecast Lab model **fits** need local/Render; reading stored forecasts / research / portfolio still work when SQLite data is present. Set env vars (`GROQ_API_KEY`, `LLM_MODEL`, …) on the Vercel project. Streamlit remains optional.

---

## 14. Configuration

| Variable | Description |
|---|---|
| `LLM_PROVIDER` | LLM provider; currently Groq only. |
| `LLM_MODEL` | Supported Groq model identifier. |
| `GROQ_API_KEY` | Groq API authentication key. |
| `DEFAULT_MARKET_DATA_PROVIDER` | Default market-data provider. |
| `UPSTOX_ACCESS_TOKEN` | Optional Upstox authentication token. |
| `APP_ENV` | Application environment. |
| `DATABASE_URL` | Database connection string. |

All sensitive values must be read from environment variables.

---

## 15. Testing

Run the complete test suite:

```bash
pytest
```

Run with coverage:

```bash
pytest --cov=src --cov-report=term-missing
```

The test suite should cover:

- Agent output validation.
- Groq API error handling.
- Evidence retrieval.
- Citation verification.
- Forecasting leakage prevention.
- Probability calibration.
- Prompt-injection resistance.
- Portfolio risk controls.
- Market shock scenarios.
- End-to-end application workflows.

Unit tests should use mocked Groq responses wherever possible to avoid unnecessary API consumption.

---

## 16. Development Roadmap

| Phase | Module | Status |
|---|---|---|
| 0 | Project setup and architecture | Planned |
| 1 | Market data acquisition | Planned |
| 2 | Evidence engine and claim verification | Planned |
| 3 | Five-agent research system | Planned |
| 4 | Quantitative forecasting | Planned |
| 5 | Trust firewall and security | Planned |
| 6 | Paper portfolio | Planned |
| 7 | Market Shock Lab | Planned |
| 8 | Streamlit dashboard | Planned |
| 9 | Final evaluation and demonstration | Planned |

Update the status as each phase is implemented and tested.

---

## 17. Key Design Decisions

### Why multiple agents instead of one AI assistant?

Different research perspectives reduce dependence on a single generated opinion and make it easier to identify conflicting evidence and overlooked risks.

### Why a Bear Analyst?

Financial research should actively challenge its own conclusions. A dedicated sceptical agent makes counterarguments part of the workflow rather than an afterthought.

### Why separate forecasting from LLM reasoning?

Language models are useful for interpreting unstructured information, but numerical probability forecasts require reproducible statistical methods and proper evaluation.

### Why an evidence ledger?

Every important research claim should be traceable to the original source. This makes the system more transparent and easier to audit.

### Why a deterministic portfolio engine?

Portfolio balances and risk controls must not depend on unpredictable language-model responses.

---

## 18. Limitations

Signal Desk is an experimental prototype.

Potential limitations include:

- Market-data provider availability and delays.
- Incomplete financial-document coverage.
- LLM hallucination risk.
- Groq rate limits and model availability.
- Limited historical observations.
- Forecast uncertainty.
- Imperfect source reliability classification.
- Potential failures in semantic claim verification.
- Limited generalisability of synthetic adversarial tests.

The application must communicate missing data, uncertain conclusions and failed API requests rather than silently filling gaps.

---

## 19. Future Scope

Potential extensions include:

- Broader NSE company coverage.
- Additional official exchange-data integrations.
- More sophisticated financial statement extraction.
- Improved source independence detection.
- Sector-specific forecasting models.
- Better temporal calibration monitoring.
- More advanced adversarial evaluations.
- Portfolio attribution analysis.
- Expanded macroeconomic scenario modelling.

---

## 20. Contributors

Developed as an AI/ML research and hackathon project.

**Project:** Signal Desk  
**Domain:** Artificial Intelligence, Financial Research, Multi-Agent Systems, Machine Learning and Quantitative Analysis.

---

## 21. Disclaimer

Signal Desk is intended for educational, research and experimental purposes.

It does not provide investment advice, guarantee market outcomes or execute real financial transactions.

All forecasts are probabilistic estimates based on available historical data and assumptions. Past performance does not guarantee future results.

Users should independently verify financial information before making investment decisions.

---

**Signal Desk — From fragmented financial information to evidence-backed research.**
