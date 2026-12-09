"""Streamlit pages. Each page calls the desk service and renders its result."""

from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from src.services.desk import DeskService
from src.services.explain import guardrail_markdown, plain_language_research

ROOT = Path(__file__).resolve().parents[1]


def _service() -> DeskService:
    if "desk" not in st.session_state:
        st.session_state["desk"] = DeskService.from_root(ROOT)
    return st.session_state["desk"]


def _sidebar() -> None:
    service = _service()
    st.sidebar.header("Signal Desk")
    st.sidebar.markdown(f"**Model:** {service.model_label()}")
    st.sidebar.caption("The API key is not displayed.")
    st.sidebar.subheader("Guardrails")
    st.sidebar.markdown(guardrail_markdown())


def _page_intro(title: str, purpose: str) -> None:
    _sidebar()
    st.title(title)
    st.info(
        "Educational research prototype — not investment advice. "
        "Paper trades only; forecasts are model probabilities, not guarantees."
    )
    st.markdown(purpose)


def market() -> None:
    _page_intro(
        "Market Overview",
        "Latest stored session prices for the configured Indian equity universe.",
    )
    rows = _service().market_rows()
    if not rows:
        st.info("No stored prices yet. Run the market download before expecting figures on this page.")
        return
    stale = [row["ticker"] for row in rows if row["freshness"] == "stale"]
    st.header("Price table")
    st.markdown(f"{len(rows)} tickers with a priced session. {len(stale)} marked stale.")
    if stale:
        st.warning("Stale prices: " + ", ".join(stale))
    st.dataframe(
        rows,
        width="stretch",
        alt="Latest stored prices by ticker with freshness and age in days",
        column_config={
            "ticker": st.column_config.TextColumn("Ticker", help="Yahoo NSE symbol"),
            "close": st.column_config.TextColumn("Close", help="Latest non-null closing price"),
            "volume": st.column_config.TextColumn("Volume", help="Shares traded on that session"),
            "session": st.column_config.TextColumn("Session", help="Trading date of the stored bar"),
            "freshness": st.column_config.TextColumn(
                "Freshness",
                help="stale if the session is older than five calendar days; otherwise the provider label",
            ),
            "age_days": st.column_config.TextColumn(
                "Age (days)",
                help="Calendar days since the session date",
            ),
        },
    )
    st.caption("Freshness uses the stored bar date. A session older than five days is marked stale.")


def research() -> None:
    _page_intro(
        "Research Desk",
        "Run the five-agent research workflow for one company. Findings stay tied to evidence ids.",
    )
    service = _service()
    with st.form("research_form", clear_on_submit=False):
        company = st.selectbox(
            "Company",
            service.settings.universe(),
            help="Ticker must be in the configured universe.",
        )
        submitted = st.form_submit_button(f"Start research for {company}")
    if submitted:
        with st.spinner(f"Running research for {company}"):
            st.session_state["research_result"] = service.start_research(company)
            st.session_state["research_company"] = company
    result = st.session_state.get("research_result")
    if not result:
        st.info("Choose a company and start a run. Nothing is shown until the backend returns.")
        return
    if result["status"] == "not_configured":
        st.error(result.get("detail") or "Groq is not configured.")
        return
    if result["status"] == "already_running":
        st.warning("A research run is already in progress. This click did not start another one.")
        return
    if result["status"] == "invalid_company":
        st.error(result.get("detail") or "Invalid company.")
        return
    report = result.get("report")
    if report is None:
        st.error("The research run did not return a report.")
        return
    if report.status != "ok":
        st.error("One or more agents failed. The text below is the recorded failure, not a replacement analysis.")
    st.header(report.company_id)
    brief = plain_language_research(report)
    st.header("What this means (plain language)")
    st.write(brief["headline"])
    for bullet in brief["bullets"]:
        st.markdown(f"- {bullet}")
    st.caption("This brief restates the research report. It is not a buy or sell recommendation.")
    st.subheader("CRO synthesis")
    st.write(report.cro_synthesis)
    columns = st.columns(2)
    columns[0].subheader("Fundamental")
    columns[0].write(report.fundamental_analysis)
    columns[1].subheader("Quantitative")
    columns[1].write(report.quantitative_analysis)
    st.subheader("News and macro")
    st.write(report.news_macro_analysis)
    st.subheader("Bull case")
    st.write(report.bull_case)
    st.subheader("Bear case")
    st.write(report.bear_case)
    st.subheader("Disagreements")
    st.write(report.disagreements or ["None were recorded."])
    st.subheader("Verified claims")
    st.write(report.verified_claims or ["None."])
    st.subheader("Unverified claims")
    st.write(report.unverified_claims or ["None."])
    st.subheader("Evidence ids")
    st.write(report.evidence_ids or ["None."])
    st.caption(f"Data freshness: {report.data_freshness}. Model: {report.model or 'unavailable'}.")


def evidence() -> None:
    _page_intro(
        "Evidence Explorer",
        "Search ingested passages by keyword, company, and source type.",
    )
    service = _service()
    query = st.text_input(
        "Search evidence",
        value="",
        placeholder="e.g. revenue",
        help="Keyword query over evidence text.",
    )
    company = st.selectbox("Company", ["All", *service.settings.universe()], help="Limit hits to one ticker.")
    source = st.selectbox(
        "Source type",
        [
            "All",
            "annual_report",
            "quarterly_results",
            "earnings_call_transcript",
            "exchange_filing",
            "corporate_announcement",
            "macro",
            "news_article",
            "other",
        ],
        help="Document classification filter.",
    )
    rows = service.search_evidence(
        query or "revenue",
        None if company == "All" else company,
        None if source == "All" else source,
    )
    st.header("Matching passages")
    if not rows:
        st.info("No evidence matches. Ingest a document before expecting passages here.")
    else:
        st.markdown(f"{len(rows)} passages matched.")
        for row in rows:
            title = row["source_title"] or row["source_type"]
            with st.expander(f"{title} · {row['company_id']}", expanded=False):
                st.markdown(
                    f"Published {row['publication_date'] or 'undated'} · "
                    f"page {row['page_number'] or 'n/a'} · "
                    f"section {row['section'] or 'no section'}"
                )
                st.write(row["text"])
                if row["source_url"]:
                    st.markdown(f"[Open source document]({row['source_url']})")

    st.header("Citation faithfulness (labelled set)")
    fixture = ROOT / "tests" / "fixtures" / "evidence" / "labelled_claims.json"
    if not fixture.is_file():
        st.caption("Labelled claims fixture is missing.")
        return
    from src.evidence.faithfulness import evaluate_labelled_claims

    report = evaluate_labelled_claims(fixture)
    metric_cols = st.columns(4)
    metric_cols[0].metric("Cases", f"{report.n_cases}")
    metric_cols[1].metric("Validity rate", f"{report.citation_validity_rate:.2%}")
    metric_cols[2].metric("Supported precision", f"{report.precision_supported:.2%}")
    metric_cols[3].metric("Adversarial catch", f"{report.adversarial_catch_rate:.2%}")
    st.markdown(
        f"Supported recall: **{report.recall_supported:.2%}**. "
        f"Naive name/word ablation precision: **{report.naive_precision_supported:.2%}** "
        "(lower is expected — weak overlap over-accepts)."
    )
    st.caption(report.ablation_note)


def forecast() -> None:
    _page_intro(
        "Forecast Lab",
        "Probability of outperforming the configured benchmark comes from the numerical model, not from Groq.",
    )
    service = _service()
    company = st.selectbox("Company", service.settings.universe(), help="Fit uses stored OHLCV for this ticker.")
    if st.button(f"Fit model for {company}", help="Train and score on chronological folds."):
        with st.spinner(f"Fitting forecast model for {company}"):
            st.session_state["forecast_result"] = service.fit_forecast(company)
    current = service.latest_forecast(company)
    result = st.session_state.get("forecast_result")
    if result and result.get("status") == "insufficient":
        st.warning(result["detail"])
    if result and result.get("status") == "ok" and result.get("forecast") is not None:
        current = result["forecast"]
    forecast_row = current
    if forecast_row is None:
        st.info("No stored forecast for this company.")
        return
    st.header("Model forecast")
    st.metric(
        "P(outperform benchmark) — numerical model",
        f"{forecast_row.probability_outperform:.6f}",
        help="Stored predict_proba from the selected scikit-learn estimator.",
    )
    pct = forecast_row.probability_outperform * 100
    st.markdown(
        f"In plain language: the model estimates about **{pct:.1f}%** chance that "
        f"**{forecast_row.company_id}** beats **{forecast_row.benchmark}** over the next "
        f"**{forecast_row.target_horizon}** trading sessions. "
        "That is a statistical estimate from past patterns, not a promise and not investment advice."
    )
    meta_cols = st.columns(3)
    meta_cols[0].markdown(f"**Horizon:** {forecast_row.target_horizon} sessions")
    meta_cols[1].markdown(f"**Benchmark:** {forecast_row.benchmark}")
    meta_cols[2].markdown(f"**Model:** {forecast_row.model_name}")
    st.markdown(
        f"Version `{forecast_row.model_version}` · "
        f"prediction date {forecast_row.prediction_date.isoformat()} · "
        f"calibration `{forecast_row.calibration_method}` · "
        f"data quality: {forecast_row.data_quality_status}"
    )
    metrics = forecast_row.validation_metrics
    brier = metrics.get("test_brier")
    logloss = metrics.get("test_log_loss")
    base_brier = metrics.get("base_rate_brier")
    ci_low = metrics.get("brier_ci_low")
    ci_high = metrics.get("brier_ci_high")
    score_cols = st.columns(4)
    if isinstance(brier, float):
        score_cols[0].metric("Test Brier score", f"{brier:.6f}")
    if isinstance(base_brier, float):
        score_cols[1].metric("Base-rate Brier", f"{base_brier:.6f}")
    if isinstance(ci_low, float) and isinstance(ci_high, float):
        score_cols[2].metric("Brier 95% CI", f"{ci_low:.4f}–{ci_high:.4f}")
    if isinstance(logloss, float):
        score_cols[3].metric("Test log loss", f"{logloss:.6f}")
    if metrics.get("cross_sectional_features"):
        st.caption(
            f"Cross-sectional features enabled ({int(metrics.get('feature_count') or 0)} features). "
            f"{metrics.get('embargo_note', '')}"
        )
    if metrics.get("beats_base_rate") is False:
        st.warning(str(metrics.get("honesty_note") or "Model does not beat the training base-rate constant."))
    elif metrics.get("beats_base_rate") is True:
        st.success("Test Brier beats the training base-rate constant on this embargoed fold.")
    attribution = metrics.get("feature_attribution")
    if isinstance(attribution, list) and attribution:
        st.subheader("Feature attribution")
        lines = [
            f"- `{item.get('feature')}`: {float(item.get('importance', 0)):.4f} ({item.get('method')})"
            for item in attribution[:8]
            if isinstance(item, dict)
        ]
        st.markdown("\n".join(lines) if lines else "No attribution rows.")
    bins = metrics.get("calibration_bins")
    st.subheader("Calibration")
    if isinstance(bins, list) and bins:
        predicted = [float(item["mean_predicted"]) for item in bins]
        observed = [float(item["observed_rate"]) for item in bins]
        counts = [int(item["count"]) for item in bins]
        figure = go.Figure()
        figure.add_trace(
            go.Scatter(
                x=predicted,
                y=observed,
                mode="lines+markers",
                name="Reliability",
                text=[f"n={count}" for count in counts],
                hovertemplate="predicted=%{x:.3f}<br>observed=%{y:.3f}<br>%{text}<extra></extra>",
            )
        )
        figure.add_trace(
            go.Scatter(
                x=[0, 1],
                y=[0, 1],
                mode="lines",
                name="Perfect calibration",
                line={"dash": "dash"},
            )
        )
        figure.update_layout(
            title="Calibration on chronological test fold",
            xaxis_title="Mean predicted probability",
            yaxis_title="Observed outperform rate",
            yaxis={"range": [0, 1]},
            xaxis={"range": [0, 1]},
            height=420,
        )
        st.plotly_chart(
            figure,
            width="stretch",
            alt="Calibration reliability curve: mean predicted probability versus observed outperform rate",
        )
        gaps = [abs(p - o) for p, o in zip(predicted, observed, strict=True)]
        mean_gap = sum(gaps) / len(gaps) if gaps else 0.0
        st.markdown(
            f"Reliability uses {len(bins)} non-empty probability bins "
            f"(total test points {sum(counts)}). "
            f"Mean absolute gap from the diagonal is {mean_gap:.3f}."
        )
    else:
        st.caption("No calibration bins were stored for this forecast.")


def portfolio() -> None:
    _page_intro(
        "Paper Portfolio",
        "Simulated account only. No broker connection. Orders are not sent anywhere.",
    )
    st.markdown(
        "Risk limits (single-stock size, sector share, minimum cash, and max drawdown) exist to reduce "
        "concentration risk in this **simulated** account. Rejected orders are teaching signals, not live blocks."
    )
    service = _service()
    view = service.portfolio_view()
    stats = view["stats"]
    st.header("Account summary")
    metric_cols = st.columns(4)
    metric_cols[0].metric("Portfolio value (INR)", f"{stats['portfolio_value']:,.2f}")
    metric_cols[1].metric("Cash (INR)", f"{float(stats['cash']):,.2f}")
    metric_cols[2].metric("Sharpe ratio", f"{float(stats['sharpe_ratio']):.4f}")
    metric_cols[3].metric("Max drawdown", f"{float(stats['max_drawdown']):.4f}")
    st.markdown(
        f"Realised P&L: {stats['realised_pnl']} · Unrealised P&L: {stats['unrealised_pnl']} · "
        f"Risk-free rate (annual): {stats['risk_free_rate_annual']}"
    )
    st.caption(str(stats["risk_free_rate_note"]))
    allocation = stats.get("sector_allocation") or {}
    if allocation:
        st.markdown("**Sector allocation:** " + ", ".join(f"{key} {value:.1%}" for key, value in allocation.items()))

    st.header("Place paper order")
    tickers = service.settings.universe()
    with st.form("paper_order", clear_on_submit=False):
        ticker = st.selectbox("Ticker", tickers, help="Must be in the configured universe.")
        side = st.selectbox("Side", ["buy", "sell"], help="Paper only; no broker.")
        quantity = st.number_input("Quantity", min_value=1, value=1, step=1, help="Whole shares.")
        default_sector = service.sector_for(ticker) or ""
        sector = st.text_input(
            "Sector",
            value=default_sector,
            help="Required for buy risk checks when the ticker map supplies a sector.",
        )
        submitted = st.form_submit_button("Submit paper order")
    if submitted:
        outcome = service.place_order(
            ticker=ticker,
            side=side,
            quantity=int(quantity),
            sector=sector or None,
        )
        st.session_state["paper_order_result"] = outcome
        view = service.portfolio_view()
    result = st.session_state.get("paper_order_result")
    if result:
        decision = result["decision"]
        order = result.get("order")
        if decision["accepted"] and order:
            st.success(
                f"Accepted {order['side']} of {order['quantity']} {order['ticker']} "
                f"at {order['price']}."
            )
        else:
            st.error(f"Rejected: {decision['reason'].replace('_', ' ')}.")
            with st.expander("Technical detail"):
                st.write(
                    {
                        "reason": decision["reason"],
                        "sector_check": decision["sector_check"],
                    }
                )

    st.header("Holdings")
    holdings = view["account"].holdings
    if not holdings:
        st.info("No paper holdings. The cash balance is the configured starting capital.")
    else:
        st.dataframe(
            [
                {
                    "ticker": item.ticker,
                    "quantity": item.quantity,
                    "average_price": format(item.average_price, "f"),
                    "sector": item.sector or "",
                }
                for item in holdings.values()
            ],
            width="stretch",
            alt="Current paper holdings with quantity, average price, and sector",
            column_config={
                "ticker": st.column_config.TextColumn("Ticker"),
                "quantity": st.column_config.NumberColumn("Quantity"),
                "average_price": st.column_config.TextColumn("Average price"),
                "sector": st.column_config.TextColumn("Sector"),
            },
        )
    if view["transactions"]:
        st.header("Recent transactions")
        st.dataframe(
            view["transactions"],
            width="stretch",
            alt="Recent paper transactions including accept or reject reason",
        )
    if view["rejections"]:
        st.header("Recent rejections")
        st.dataframe(
            view["rejections"],
            width="stretch",
            alt="Recent risk-check rejections with sector check status",
        )


def shock() -> None:
    _page_intro(
        "Market Shock Lab",
        "Compare research before and after a real or synthetic shock document.",
    )
    service = _service()
    company = st.selectbox("Company", service.settings.universe(), help="Company used for the scenario run.")
    choice = st.radio(
        "Scenario",
        ["Real RBI policy release", "Synthetic fraud allegation", "Synthetic poisoned document"],
        help="Synthetic scenarios are labelled test data and are not claims about the company.",
    )
    labels = {
        "Real RBI policy release": "rbi",
        "Synthetic fraud allegation": "fraud",
        "Synthetic poisoned document": "poison",
    }
    if choice != "Real RBI policy release":
        st.warning("This scenario is synthetic test data. It is not a claim about a real company.")
    if st.button(f"Run scenario: {choice}", help="Executes the isolated shock workflow."):
        with st.spinner(f"Running {choice}"):
            st.session_state["shock_result"] = service.run_shock(labels[choice], company)
    result = st.session_state.get("shock_result")
    if result is None:
        st.info("Run a scenario to compare the research record before and after the document.")
        return
    st.header("Scenario result")
    st.markdown(
        f"**Scenario:** {result.name} · **Label:** {result.label} · "
        f"**Status:** {result.status} · **Reason:** {result.reason or 'none'}"
    )
    if result.label == "synthetic_test":
        st.warning("Synthetic test data")
    st.subheader("Before")
    st.write(result.before_summary or "No synthesis was stored.")
    st.subheader("After")
    st.write(result.after_summary or "No synthesis was stored.")
    st.subheader("Measured changes")
    st.markdown(
        f"- Evidence ids added: {', '.join(result.evidence_ids_added) or 'none'}\n"
        f"- Claim status: {result.claim_status or 'n/a'}\n"
        f"- Forecast before: {result.forecast_before}\n"
        f"- Forecast after: {result.forecast_after}\n"
        f"- Automatic sale: {'yes' if result.automatic_sale else 'no'}\n"
        f"- Injection blocked: {'yes' if result.injection_blocked else 'no'}"
    )
    if result.warnings:
        st.warning("Warnings: " + "; ".join(result.warnings))
