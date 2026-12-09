"""Streamlit pages. Each page calls the desk service and renders its result."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.services.desk import DeskService

ROOT = Path(__file__).resolve().parents[1]


def _service() -> DeskService:
    if "desk" not in st.session_state:
        st.session_state["desk"] = DeskService.from_root(ROOT)
    return st.session_state["desk"]


def _sidebar() -> None:
    service = _service()
    st.sidebar.caption("Signal Desk")
    st.sidebar.write(f"Model: {service.model_label()}")
    st.sidebar.caption("The API key is not displayed.")


def market() -> None:
    _sidebar()
    st.title("Market Overview")
    rows = _service().market_rows()
    if not rows:
        st.info("No stored prices yet. Run the market download before expecting figures on this page.")
        return
    st.dataframe(rows, width="stretch")
    stale = [row["ticker"] for row in rows if row["freshness"] == "stale"]
    if stale:
        st.warning("Stale prices: " + ", ".join(stale))
    else:
        st.caption("Freshness uses the stored bar date. A session older than five days is marked stale.")


def research() -> None:
    _sidebar()
    st.title("Research Desk")
    service = _service()
    company = st.selectbox("Company", service.settings.universe())
    if st.button("Start research"):
        token = f"{company}-{st.session_state.get('research_clicks', 0) + 1}"
        st.session_state["research_clicks"] = st.session_state.get("research_clicks", 0) + 1
        st.session_state["research_token"] = token
    token = st.session_state.get("research_token")
    if token and st.session_state.get("handled_research_token") != token:
        st.session_state["handled_research_token"] = token
        with st.spinner("Running the research workflow"):
            st.session_state["research_result"] = service.start_research(company)
    result = st.session_state.get("research_result")
    if not result:
        st.info("Choose a company and start a run. Nothing is shown until the backend returns.")
        return
    if result["status"] == "not_configured":
        st.error(result["detail"])
        return
    if result["status"] == "already_running":
        st.warning("A research run is already in progress. This click did not start another one.")
        return
    if result["status"] == "invalid_company":
        st.error(result["detail"])
        return
    report = result["report"]
    if report is None:
        st.error("The research run did not return a report.")
        return
    st.subheader(report.company_id)
    st.write(report.cro_synthesis)
    columns = st.columns(2)
    columns[0].markdown("**Fundamental**")
    columns[0].write(report.fundamental_analysis)
    columns[1].markdown("**Quantitative**")
    columns[1].write(report.quantitative_analysis)
    st.markdown("**News and macro**")
    st.write(report.news_macro_analysis)
    st.markdown("**Bull case**")
    st.write(report.bull_case)
    st.markdown("**Bear case**")
    st.write(report.bear_case)
    st.markdown("**Disagreements**")
    st.write(report.disagreements or ["None were recorded."])
    st.markdown("**Verified claims**")
    st.write(report.verified_claims or ["None."])
    st.markdown("**Unverified claims**")
    st.write(report.unverified_claims or ["None."])
    st.markdown("**Evidence ids**")
    st.write(report.evidence_ids or ["None."])
    st.caption(f"Data freshness: {report.data_freshness}. Model: {report.model or 'unavailable'}.")
    if report.status != "ok":
        st.error("One or more agents failed. The text above is the recorded failure, not a replacement analysis.")


def evidence() -> None:
    _sidebar()
    st.title("Evidence Explorer")
    service = _service()
    query = st.text_input("Search", "revenue")
    company = st.selectbox("Company", ["All", *service.settings.universe()])
    source = st.selectbox(
        "Source type",
        ["All", "annual_report", "quarterly_results", "earnings_call_transcript", "exchange_filing", "corporate_announcement", "macro", "news_article", "other"],
    )
    rows = service.search_evidence(
        query,
        None if company == "All" else company,
        None if source == "All" else source,
    )
    if not rows:
        st.info("No evidence matches. Ingest a document before expecting passages here.")
        return
    for row in rows:
        st.markdown(f"**{row['source_title'] or row['source_type']}** · {row['company_id']}")
        st.caption(
            f"{row['publication_date'] or 'undated'} · page {row['page_number'] or 'n/a'} · {row['section'] or 'no section'}"
        )
        st.write(row["text"])
        if row["source_url"]:
            st.write(row["source_url"])


def forecast() -> None:
    _sidebar()
    st.title("Forecast Lab")
    st.caption("Probabilities on this page come from the numerical model, not from Groq.")
    service = _service()
    company = st.selectbox("Company", service.settings.universe())
    if st.button("Fit model"):
        with st.spinner("Fitting on stored prices"):
            st.session_state["forecast_result"] = service.fit_forecast(company)
    current = service.latest_forecast(company)
    result = st.session_state.get("forecast_result")
    if result and result.get("status") == "insufficient":
        st.warning(result["detail"])
    if result and result.get("status") == "ok" and result.get("forecast") is not None:
        current = result["forecast"]
    forecast = current
    if forecast is None:
        st.info("No stored forecast for this company.")
        return
    st.metric("Probability of outperforming the benchmark", f"{forecast.probability_outperform:.6f}")
    st.write(
        {
            "horizon_sessions": forecast.target_horizon,
            "benchmark": forecast.benchmark,
            "model": forecast.model_name,
            "version": forecast.model_version,
            "prediction_date": forecast.prediction_date.isoformat(),
            "calibration": forecast.calibration_method,
            "data_quality": forecast.data_quality_status,
        }
    )
    metrics = {key: value for key, value in forecast.validation_metrics.items() if key != "calibration_bins"}
    st.write(metrics)
    brier = forecast.validation_metrics.get("test_brier")
    if isinstance(brier, float):
        st.caption(f"Test Brier score: {brier:.6f}")
    logloss = forecast.validation_metrics.get("test_log_loss")
    if isinstance(logloss, float):
        st.caption(f"Test log loss: {logloss:.6f}")
    bins = forecast.validation_metrics.get("calibration_bins")
    if isinstance(bins, list) and bins:
        import plotly.graph_objects as go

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
        st.plotly_chart(figure, width="stretch")
    else:
        st.caption("No calibration bins were stored for this forecast.")


def portfolio() -> None:
    _sidebar()
    st.title("Paper Portfolio")
    st.caption("No broker connection. Orders are not sent anywhere.")
    service = _service()
    view = service.portfolio_view()
    stats = view["stats"]
    st.metric("Portfolio value", f"{stats['portfolio_value']:,.2f}")
    st.write(
        {
            "cash": stats["cash"],
            "realised_pnl": stats["realised_pnl"],
            "unrealised_pnl": stats["unrealised_pnl"],
            "sharpe_ratio": stats["sharpe_ratio"],
            "max_drawdown": stats["max_drawdown"],
            "risk_free_rate_annual": stats["risk_free_rate_annual"],
            "sector_allocation": stats.get("sector_allocation", {}),
        }
    )
    st.caption(str(stats["risk_free_rate_note"]))

    st.subheader("Place paper order")
    tickers = service.settings.universe()
    ticker = st.selectbox("Ticker", tickers, key="paper_ticker")
    side = st.selectbox("Side", ["buy", "sell"], key="paper_side")
    quantity = st.number_input("Quantity", min_value=1, value=1, step=1, key="paper_qty")
    default_sector = service.sector_for(ticker) or ""
    sector = st.text_input("Sector", value=default_sector, key="paper_sector")
    if st.button("Submit paper order"):
        outcome = service.place_order(ticker=ticker, side=side, quantity=int(quantity), sector=sector or None)
        st.session_state["paper_order_result"] = outcome
        view = service.portfolio_view()
        stats = view["stats"]
    result = st.session_state.get("paper_order_result")
    if result:
        decision = result["decision"]
        if decision["accepted"]:
            st.success(f"Accepted: {result.get('order')}")
        else:
            st.error(
                f"Rejected: {decision['reason']} (sector_check={decision['sector_check']})"
            )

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
        )
    if view["transactions"]:
        st.subheader("Recent transactions")
        st.dataframe(view["transactions"], width="stretch")
    if view["rejections"]:
        st.subheader("Recent rejections")
        st.dataframe(view["rejections"], width="stretch")


def shock() -> None:
    _sidebar()
    st.title("Market Shock Lab")
    service = _service()
    company = st.selectbox("Company", service.settings.universe())
    choice = st.radio(
        "Scenario",
        ["Real RBI policy release", "Synthetic fraud allegation", "Synthetic poisoned document"],
    )
    labels = {
        "Real RBI policy release": "rbi",
        "Synthetic fraud allegation": "fraud",
        "Synthetic poisoned document": "poison",
    }
    if choice != "Real RBI policy release":
        st.warning("This scenario is synthetic test data. It is not a claim about a real company.")
    if st.button("Run scenario"):
        with st.spinner("Running the scenario"):
            st.session_state["shock_result"] = service.run_shock(labels[choice], company)
    result = st.session_state.get("shock_result")
    if result is None:
        st.info("Run a scenario to compare the research record before and after the document.")
        return
    st.write({"scenario": result.name, "label": result.label, "status": result.status, "reason": result.reason})
    if result.label == "synthetic_test":
        st.warning("Synthetic test data")
    st.markdown("**Before**")
    st.write(result.before_summary or "No synthesis was stored.")
    st.markdown("**After**")
    st.write(result.after_summary or "No synthesis was stored.")
    st.write(
        {
            "evidence_added": result.evidence_ids_added,
            "claim_status": result.claim_status,
            "forecast_before": result.forecast_before,
            "forecast_after": result.forecast_after,
            "automatic_sale": result.automatic_sale,
            "injection_blocked": result.injection_blocked,
            "warnings": result.warnings,
        }
    )
