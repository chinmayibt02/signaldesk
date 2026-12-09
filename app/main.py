"""Signal Desk dashboard. Business logic lives in src/services."""

from __future__ import annotations

import streamlit as st

from app.views import evidence, forecast, market, portfolio, research, shock


def run() -> None:
    st.set_page_config(
        page_title="Signal Desk",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.sidebar.markdown(
        "**Educational research prototype — not investment advice.** "
        "Paper trades only. Forecasts are model probabilities, not guarantees."
    )
    navigation = st.navigation(
        [
            st.Page(market, title="Market Overview", url_path="market"),
            st.Page(research, title="Research Desk", url_path="research"),
            st.Page(evidence, title="Evidence Explorer", url_path="evidence"),
            st.Page(forecast, title="Forecast Lab", url_path="forecast"),
            st.Page(portfolio, title="Paper Portfolio", url_path="portfolio"),
            st.Page(shock, title="Market Shock Lab", url_path="shock"),
        ]
    )
    navigation.run()


if __name__ == "__main__":
    run()
