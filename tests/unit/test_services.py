"""Service behaviour the dashboard depends on."""

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from src.config.settings import Settings
from src.data.providers.base import Freshness, PriceBar
from src.data.storage.market_storage import MarketStorage
from src.data.validation.market_validation import ValidationReport
from src.services.desk import DeskService


def test_missing_groq_configuration_is_visible(tmp_path: Path):
    settings = Settings(
        signal_desk_db_path=tmp_path / "missing.sqlite",
        llm_model="",
        groq_api_key="",
    )
    service = DeskService(settings, tmp_path)
    result = service.start_research("RELIANCE.NS")
    assert result["status"] == "not_configured"
    assert result["report"] is None
    assert "GROQ_API_KEY" in result["detail"]


def test_empty_database_has_no_market_rows_or_evidence(tmp_path: Path):
    settings = Settings(
        signal_desk_db_path=tmp_path / "missing.sqlite",
        llm_model="",
        groq_api_key="",
    )
    service = DeskService(settings, tmp_path)
    assert service.market_rows() == []
    assert service.search_evidence("revenue", "RELIANCE.NS", None) == []
    assert service.model_label() == "not configured"


def test_a_second_research_call_does_not_start(tmp_path: Path):
    settings = Settings(signal_desk_db_path=tmp_path / "missing.sqlite", groq_api_key="test-key", llm_model="unit-test-model")
    service = DeskService(settings, tmp_path)
    service._running = True
    result = service.start_research("RELIANCE.NS")
    assert result["status"] == "already_running"
    assert result["report"] is None


def _seed_price(tmp_path: Path, ticker: str = "RELIANCE.NS", close: str = "100") -> DeskService:
    db_path = tmp_path / "desk.sqlite"
    data_dir = tmp_path / "data"
    settings = Settings(signal_desk_db_path=db_path, signal_desk_data_dir=data_dir)
    storage = MarketStorage(data_dir, db_path)
    now = datetime.now(timezone.utc)
    bar = PriceBar(
        ticker=ticker,
        bar_date=date.today(),
        open=Decimal(close),
        high=Decimal(close),
        low=Decimal(close),
        close=Decimal(close),
        adj_close=Decimal(close),
        volume=Decimal("1000"),
        provider="unit_test",
        retrieved_at=now,
        freshness=Freshness.HISTORICAL,
    )
    storage.replace_bars(
        [bar],
        tickers=[ticker],
        benchmark_ticker="^NSEI",
        run_id="unit-test-run",
        provider="unit_test",
        started_at=now,
        status="ok",
        error=None,
        report=ValidationReport(
            rows_in=1,
            rows_out=1,
            missing_session_check="skipped_unit_test",
        ),
    )
    return DeskService(settings, tmp_path)


def test_place_order_accepts_small_buy_and_rejects_oversized(tmp_path: Path):
    service = _seed_price(tmp_path)
    accepted = service.place_order(ticker="RELIANCE.NS", side="buy", quantity=10, sector="Energy")
    assert accepted["status"] == "accepted"
    assert accepted["decision"]["accepted"] is True
    assert accepted["account"].holdings["RELIANCE.NS"].quantity == 10
    view = service.portfolio_view()
    assert view["transactions"]
    assert view["transactions"][0]["accepted"] == "yes"

    rejected = service.place_order(ticker="RELIANCE.NS", side="buy", quantity=2000, sector="Energy")
    assert rejected["status"] == "rejected"
    assert rejected["decision"]["reason"] in {"position_limit", "cash_reserve", "insufficient_cash"}
    assert service.portfolio_view()["rejections"]
