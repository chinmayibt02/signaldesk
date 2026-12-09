"""Unit tests for market ingestion.

The prices in this module are synthetic test fixtures. They are not market data
and the downloader does not read them.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from src.data.features.market_features import build_market_features
from src.data.ingestion.market_ingestion import MarketIngestion
from src.data.ingestion.normalize import normalize_ohlcv_frame
from src.data.providers.base import Freshness, HistoryRequest, HistoryResult, PriceBar
from src.data.providers.upstox import UpstoxProvider
from src.data.providers.yahoo_finance import YahooFinanceProvider
from src.data.storage.market_storage import MarketStorage
from src.data.validation.market_validation import validate_bars

FIXTURE_LABEL = "synthetic_test_fixture_not_market_data"
ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def test_fixture_directory_is_labelled():
    payload = json.loads((ROOT / "tests" / "fixtures" / "market" / "FIXTURE_LABEL.json").read_text(encoding="utf-8"))
    assert payload["label"] == "synthetic_test_fixture"
    assert payload["not_market_data"] is True


def _frame(rows: list[dict], tz: str | None = "Asia/Kolkata") -> pd.DataFrame:
    index = pd.DatetimeIndex([row["date"] for row in rows])
    if tz:
        index = index.tz_localize(tz)
    return pd.DataFrame(
        {
            "Open": [row.get("open") for row in rows],
            "High": [row.get("high") for row in rows],
            "Low": [row.get("low") for row in rows],
            "Close": [row.get("close") for row in rows],
            "Adj Close": [row.get("adj") for row in rows],
            "Volume": [row.get("volume") for row in rows],
        },
        index=index,
    )


def _bar(**overrides) -> PriceBar:
    payload = dict(
        ticker="SYNTH.NS",
        bar_date=date(2024, 1, 2),
        open=Decimal("10"),
        high=Decimal("12"),
        low=Decimal("9"),
        close=Decimal("11"),
        adj_close=Decimal("11"),
        volume=Decimal("100"),
        provider="fixture",
        retrieved_at=NOW,
        freshness=Freshness.HISTORICAL,
        adjustment_method="fixture",
    )
    payload.update(overrides)
    return PriceBar(**payload)


def test_normalize_keeps_missing_values_and_marks_historical():
    frame = _frame(
        [
            {"date": "2024-01-02", "open": 10, "high": 11, "low": 9, "close": None, "adj": 10, "volume": 5},
            {"date": "2024-01-03", "open": 10, "high": 11, "low": 9, "close": 10, "adj": None, "volume": 5},
        ]
    )
    bars = normalize_ohlcv_frame(
        frame,
        ticker="SYNTH.NS",
        provider="yahoo_finance",
        retrieved_at=NOW,
        freshness=Freshness.HISTORICAL,
        adjustment_method="yahoo_chart_adjclose",
        timezone_name="Asia/Kolkata",
        raw_path=None,
    )
    assert len(bars) == 2
    assert bars[0].close is None
    assert bars[1].adj_close is None
    assert bars[0].freshness is Freshness.HISTORICAL
    assert bars[0].provider == "yahoo_finance"
    assert bars[0].retrieved_at == NOW


def test_naive_timezone_is_flagged_and_not_reassigned():
    frame = _frame(
        [{"date": "2024-01-02", "open": 10, "high": 11, "low": 9, "close": 10, "adj": 10, "volume": 1}],
        tz=None,
    )
    bars = normalize_ohlcv_frame(
        frame,
        ticker="SYNTH.NS",
        provider="fixture",
        retrieved_at=NOW,
        freshness=Freshness.HISTORICAL,
        adjustment_method=None,
        timezone_name="Asia/Kolkata",
        raw_path=None,
    )
    assert bars[0].bar_date == date(2024, 1, 2)
    assert bars[0].source_timezone is None
    assert "inconsistent_timezone" in bars[0].quality_flags


def test_invalid_ohlcv_duplicate_volume_and_missing_are_kept():
    bars = [
        _bar(bar_date=date(2024, 1, 2), close=None, volume=None, adj_close=None),
        _bar(bar_date=date(2024, 1, 3), high=Decimal("8"), low=Decimal("9")),
        _bar(bar_date=date(2024, 1, 4), volume=Decimal("-1")),
        _bar(bar_date=date(2024, 1, 5), volume=Decimal("1.5")),
        _bar(bar_date=date(2024, 1, 6)),
        _bar(bar_date=date(2024, 1, 6), close=Decimal("12")),
    ]
    flagged, report = validate_bars(
        bars,
        benchmark_bars=None,
        benchmark_ticker="^NSEI",
        requested_start=date(2024, 1, 2),
        as_of=NOW,
        history_years=1,
    )
    assert len(flagged) == len(bars)
    assert report.rows_in == report.rows_out
    codes = report.counts()
    assert codes["missing_ohlcv"] >= 1
    assert codes["null_adj_close"] == 1
    assert codes["ohlc_inconsistent"] == 1
    assert codes["negative_volume"] == 1
    assert codes["impossible_volume"] == 1
    assert codes["duplicate_ticker_date"] == 2
    assert report.missing_session_check == "not_run_benchmark_missing"
    duplicate_rows = [bar for bar in flagged if bar.bar_date == date(2024, 1, 6)]
    assert len(duplicate_rows) == 2
    assert all("duplicate_ticker_date" in bar.quality_flags for bar in duplicate_rows)


def test_missing_sessions_are_reported_not_inserted():
    benchmark = [
        _bar(ticker="^NSEI", bar_date=date(2024, 1, 2)),
        _bar(ticker="^NSEI", bar_date=date(2024, 1, 3)),
        _bar(ticker="^NSEI", bar_date=date(2024, 1, 4)),
    ]
    equity = [_bar(bar_date=date(2024, 1, 2)), _bar(bar_date=date(2024, 1, 4))]
    flagged, report = validate_bars(
        equity,
        benchmark_bars=benchmark,
        benchmark_ticker="^NSEI",
        requested_start=date(2024, 1, 1),
        as_of=NOW,
        history_years=1,
    )
    assert len(flagged) == 2
    missing = [issue for issue in report.issues if issue.code == "missing_session"]
    assert [issue.bar_date for issue in missing] == [date(2024, 1, 3)]
    assert report.missing_session_check == "compared_with_retrieved_benchmark"


def test_benchmark_gap_and_zero_volume_are_kept():
    equities = [
        _bar(ticker="AAA.NS", bar_date=date(2024, 1, 2), volume=Decimal("0")),
        _bar(ticker="BBB.NS", bar_date=date(2024, 1, 2), volume=Decimal("0")),
    ]
    benchmark = [_bar(ticker="^NSEI", bar_date=date(2024, 1, 3), volume=Decimal("0"))]
    flagged, report = validate_bars(
        equities + benchmark,
        benchmark_bars=benchmark,
        benchmark_ticker="^NSEI",
        requested_start=date(2024, 1, 1),
        as_of=NOW,
        history_years=1,
    )
    assert len(flagged) == 3
    assert all("zero_volume" in bar.quality_flags for bar in flagged if bar.ticker != "^NSEI")
    assert all("zero_volume" not in bar.quality_flags for bar in flagged if bar.ticker == "^NSEI")
    gaps = [issue for issue in report.issues if issue.code == "missing_session" and issue.ticker == "^NSEI"]
    assert [issue.bar_date for issue in gaps] == [date(2024, 1, 2)]


def test_stale_and_short_history_are_reported():
    bars = [
        _bar(bar_date=date(2026, 1, 1)),
        _bar(bar_date=date(2026, 1, 2)),
    ]
    _, report = validate_bars(
        bars,
        benchmark_bars=None,
        benchmark_ticker="^NSEI",
        requested_start=date(2021, 12, 9),
        as_of=NOW,
        history_years=5,
    )
    assert report.counts()["stale_data"] == 1
    assert report.counts()["insufficient_history"] == 1


def test_null_adjusted_close_is_not_used_in_features():
    bars = [
        _bar(bar_date=date(2024, 1, 2), adj_close=Decimal("10")),
        _bar(bar_date=date(2024, 1, 3), adj_close=None),
        _bar(bar_date=date(2024, 1, 4), adj_close=Decimal("12")),
    ]
    rows, meta = build_market_features(bars, benchmark_bars=None, benchmark_ticker="^NSEI")
    assert meta["benchmark_used"] is False
    assert rows[1]["ret_5"] == ""
    assert rows[2]["ret_5"] == ""
    assert all(row["rel_ret_20"] == "" for row in rows)


def test_feature_window_does_not_read_future_bars():
    def series(last: str) -> list[PriceBar]:
        prices = ["10", "11", "12", "13", "14", last]
        return [
            _bar(bar_date=date(2024, 1, index + 1), adj_close=Decimal(price), close=Decimal(price))
            for index, price in enumerate(prices)
        ]

    early, _ = build_market_features(series("15"), None, "^NSEI")
    later, _ = build_market_features(series("90"), None, "^NSEI")
    assert early[4]["ret_5"] == later[4]["ret_5"] == ""
    assert early[4]["adj_close"] == later[4]["adj_close"]
    assert early[5]["ret_5"] != later[5]["ret_5"]


def test_relative_return_uses_only_a_retrieved_benchmark():
    equity = [
        _bar(bar_date=date(2024, 1, 2), adj_close=Decimal("100")),
        _bar(bar_date=date(2024, 1, 3), adj_close=Decimal("110")),
    ]
    benchmark = [
        _bar(ticker="^NSEI", bar_date=date(2024, 1, 2), adj_close=Decimal("100")),
        _bar(ticker="^NSEI", bar_date=date(2024, 1, 3), adj_close=Decimal("100")),
    ]
    # Window of 1 is not a named feature; ret_20 needs 20 sessions, so rel stays blank.
    rows, meta = build_market_features(equity, benchmark, "^NSEI")
    assert meta["benchmark_used"] is True
    assert rows[1]["rel_ret_20"] == ""

    long_equity = [
        _bar(bar_date=date(2024, 1, day), adj_close=Decimal(100 + day))
        for day in range(1, 25)
    ]
    long_bench = [
        _bar(ticker="^NSEI", bar_date=date(2024, 1, day), adj_close=Decimal("100"))
        for day in range(1, 25)
    ]
    built, meta = build_market_features(long_equity, long_bench, "^NSEI")
    assert meta["benchmark_used"] is True
    assert built[20]["rel_ret_20"] != ""
    assert built[19]["rel_ret_20"] == ""


def test_storage_round_trip_keeps_flags_and_nulls(tmp_path: Path):
    storage = MarketStorage(tmp_path / "data", tmp_path / "data" / "database" / "signal_desk.sqlite")
    bars = [_bar(close=None), _bar(bar_date=date(2024, 1, 3), volume=Decimal("-2"))]
    flagged, report = validate_bars(
        bars,
        benchmark_bars=None,
        benchmark_ticker="^NSEI",
        requested_start=date(2024, 1, 1),
        as_of=NOW,
        history_years=1,
    )
    storage.replace_bars(
        flagged,
        tickers=["SYNTH.NS"],
        benchmark_ticker="^NSEI",
        run_id="run-1",
        provider="fixture",
        started_at=NOW,
        status="ok",
        error=None,
        report=report,
    )
    loaded = storage.load_bars("SYNTH.NS")
    assert len(loaded) == 2
    assert loaded[0].close is None
    assert loaded[1].volume == Decimal("-2")
    assert "missing_ohlcv" in loaded[0].quality_flags
    assert "negative_volume" in loaded[1].quality_flags
    text = (tmp_path / "data" / "processed" / "market" / "daily_bars.csv").read_text(encoding="utf-8")
    assert "SYNTH.NS" in text


def test_yahoo_provider_parses_frame_and_does_not_fill(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    frame = _frame(
        [
            {"date": "2024-01-02", "open": 10, "high": 12, "low": 9, "close": 11, "adj": 10.5, "volume": 100},
            {"date": "2024-01-03", "open": 11, "high": 12, "low": 10, "close": None, "adj": None, "volume": 0},
        ]
    )

    class FakeTicker:
        def __init__(self, symbol: str) -> None:
            self.symbol = symbol

        def history(self, **kwargs):
            assert kwargs["auto_adjust"] is False
            assert kwargs["repair"] is False
            return frame

    monkeypatch.setattr("src.data.providers.yahoo_finance.yf.Ticker", FakeTicker)
    provider = YahooFinanceProvider(tmp_path / "raw")
    result = provider.fetch_history(
        HistoryRequest(ticker="SYNTH.NS", start=date(2024, 1, 1), end=date(2024, 1, 3))
    )
    assert result.status == "ok"
    assert len(result.bars) == 2
    assert result.bars[1].close is None
    assert result.bars[0].adj_close == Decimal("10.5")
    assert result.bars[0].freshness is Freshness.HISTORICAL
    assert result.raw_path is not None
    assert Path(result.raw_path).is_file()
    quote = provider.fetch_quote("SYNTH.NS")
    assert quote.freshness is Freshness.DELAYED
    assert quote.detail.startswith("yahoo_daily_close")


def test_yahoo_provider_empty_and_failed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            pass

        def history(self, **kwargs):
            return pd.DataFrame()

    monkeypatch.setattr("src.data.providers.yahoo_finance.yf.Ticker", EmptyTicker)
    provider = YahooFinanceProvider(tmp_path / "raw")
    missing = provider.fetch_history(HistoryRequest(ticker="MISSING.NS", start=date(2024, 1, 1), end=date(2024, 1, 3)))
    assert missing.status == "unavailable"
    assert missing.bars == []
    assert missing.error == "symbol_unavailable"

    class BrokenTicker:
        def __init__(self, symbol: str) -> None:
            pass

        def history(self, **kwargs):
            raise RuntimeError("HTTP 404 not found")

    monkeypatch.setattr("src.data.providers.yahoo_finance.yf.Ticker", BrokenTicker)
    failed = provider.fetch_history(HistoryRequest(ticker="BROKEN.NS", start=date(2024, 1, 1), end=date(2024, 1, 3)))
    assert failed.status == "unavailable"
    assert failed.bars == []
    assert "404" in (failed.error or "")


def test_ingestion_stores_partial_failure_without_a_fake_benchmark(tmp_path: Path):
    class FakeProvider:
        name = "fixture"

        def fetch_history(self, request: HistoryRequest) -> HistoryResult:
            if request.ticker == "^MISSING":
                return HistoryResult(
                    ticker=request.ticker,
                    status="unavailable",
                    bars=[],
                    error="symbol_unavailable",
                    retrieved_at=NOW,
                    requested_start=request.start,
                    requested_end=request.end,
                )
            bar = _bar(ticker=request.ticker, bar_date=date(2024, 1, 2))
            return HistoryResult(
                ticker=request.ticker,
                status="ok",
                bars=[bar],
                retrieved_at=NOW,
                requested_start=request.start,
                requested_end=request.end,
            )

    storage = MarketStorage(tmp_path / "data", tmp_path / "db.sqlite")
    summary = MarketIngestion(FakeProvider(), storage, history_years=1).run(
        ["AAA.NS"],
        "^MISSING",
        date(2024, 1, 1),
        date(2024, 1, 5),
    )
    assert summary.benchmark.status == "unavailable"
    assert summary.tickers[0].status == "ok"
    assert summary.rows_stored == 1
    assert any("Benchmark" in item for item in summary.limitations)
    catalogue = json.loads(Path(summary.catalogue_path).read_text(encoding="utf-8"))
    features = next(item for item in catalogue["datasets"] if item["dataset_id"] == "market.features")
    assert features["benchmark_used"] is False
    loaded = storage.load_bars()
    assert [bar.ticker for bar in loaded] == ["AAA.NS"]


def test_upstox_without_token_does_not_connect(monkeypatch: pytest.MonkeyPatch):
    def fail_get(*args, **kwargs):
        raise AssertionError("quote request should not be sent")

    def fail_connect(*args, **kwargs):
        raise AssertionError("websocket should not open")

    monkeypatch.setattr("src.data.providers.upstox.requests.Session.get", fail_get)
    monkeypatch.setattr("websockets.sync.client.connect", fail_connect)
    provider = UpstoxProvider(access_token="")
    status = provider.status()
    assert status.available is False
    assert status.detail == "credentials_absent"
    quote = provider.fetch_quote("NSE_EQ|INE000A00000")
    assert quote.freshness is Freshness.UNAVAILABLE
    assert quote.detail == "credentials_absent"
    ticks = provider.stream(["NSE_EQ|INE000A00000"])
    assert ticks[0].detail == "credentials_absent"
    history = provider.fetch_history(HistoryRequest(ticker="RELIANCE.NS", start=date(2024, 1, 1), end=date(2024, 1, 2)))
    assert history.status == "unavailable"


def test_upstox_authentication_failure_and_live_timestamp(monkeypatch: pytest.MonkeyPatch):
    class Response:
        def __init__(self, status_code: int, payload: dict | None = None) -> None:
            self.status_code = status_code
            self._payload = payload or {}

        def json(self):
            return self._payload

    calls = {"count": 0}

    def fake_get(self, url, params=None, headers=None, timeout=None):
        calls["count"] += 1
        assert headers["Authorization"].startswith("Bearer ")
        assert "NSE_EQ|INE000" in params["instrument_key"]
        if calls["count"] == 1:
            return Response(401)
        return Response(
            200,
            {
                "status": "success",
                "data": {
                    "NSE_EQ:INE000": {
                        "last_price": 250.5,
                        "timestamp": "1765200000000",
                        "symbol": "SYNTH",
                        "ohlc": {"open": 240, "high": 255, "low": 239, "close": 250},
                    }
                },
            },
        )

    monkeypatch.setattr("requests.Session.get", fake_get)
    provider = UpstoxProvider(access_token="test-token")
    denied = provider.fetch_quote("NSE_EQ|INE000")
    assert denied.detail == "authentication_failed"
    quote = provider.fetch_quote("NSE_EQ|INE000")
    assert quote.freshness is Freshness.LIVE
    assert quote.price == Decimal("250.5")
    assert quote.quote_time is not None
    assert quote.quote_time.tzinfo is not None
    assert quote.ticker == "SYNTH"
