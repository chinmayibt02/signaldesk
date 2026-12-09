"""Download, validate, and store a configurable watchlist and benchmark."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import date, datetime, timezone
from typing import Protocol

from pydantic import BaseModel, Field

from src.data.features.market_features import build_market_features
from src.data.providers.base import HistoryRequest, HistoryResult
from src.data.providers.yahoo_finance import PROVIDER_NAME, session_is_open
from src.data.storage.market_storage import MarketStorage
from src.data.validation.market_validation import validate_bars

logger = logging.getLogger(__name__)


class HistorySource(Protocol):
    name: str

    def fetch_history(self, request: HistoryRequest) -> HistoryResult: ...


class TickerFetch(BaseModel):
    ticker: str
    status: str
    rows: int
    date_min: date | None = None
    date_max: date | None = None
    error: str | None = None
    raw_path: str | None = None
    retrieved_at: datetime | None = None
    is_benchmark: bool = False


class IngestionSummary(BaseModel):
    run_id: str
    started_at: datetime
    benchmark: TickerFetch
    tickers: list[TickerFetch]
    rows_stored: int
    date_min: date | None = None
    date_max: date | None = None
    validation_issue_counts: dict[str, int] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    catalogue_path: str
    features_path: str | None = None
    features_rows: int = 0
    succeeded: list[str] = Field(default_factory=list)
    failed: list[str] = Field(default_factory=list)


class MarketIngestion:
    def __init__(
        self,
        provider: HistorySource,
        storage: MarketStorage,
        *,
        timezone_name: str = "Asia/Kolkata",
        history_years: int = 5,
        pause_seconds: float = 0.0,
    ) -> None:
        self.provider = provider
        self.storage = storage
        self.timezone_name = timezone_name
        self.history_years = history_years
        self.pause_seconds = pause_seconds

    def run(
        self,
        tickers: list[str],
        benchmark: str,
        start: date,
        end: date,
    ) -> IngestionSummary:
        started_at = datetime.now(timezone.utc)
        run_id = str(uuid.uuid4())
        self.storage.ensure_layout()

        benchmark_result = self.provider.fetch_history(
            HistoryRequest(ticker=benchmark, start=start, end=end, interval="1d")
        )
        logger.info(
            "fetched %s status=%s rows=%s",
            benchmark,
            benchmark_result.status,
            len(benchmark_result.bars),
        )
        ticker_results = []
        for ticker in tickers:
            if self.pause_seconds:
                time.sleep(self.pause_seconds)
            result = self.provider.fetch_history(
                HistoryRequest(ticker=ticker, start=start, end=end, interval="1d")
            )
            logger.info("fetched %s status=%s rows=%s", ticker, result.status, len(result.bars))
            ticker_results.append(result)

        benchmark_bars = list(benchmark_result.bars)
        equity_bars = [bar for result in ticker_results for bar in result.bars]
        combined = benchmark_bars + equity_bars
        flagged, report = validate_bars(
            combined,
            benchmark_bars=benchmark_bars if benchmark_result.status == "ok" and benchmark_bars else None,
            benchmark_ticker=benchmark,
            requested_start=start,
            as_of=started_at,
            history_years=self.history_years,
        )
        if benchmark_result.status != "ok":
            report.limitations.append(
                f"Benchmark {benchmark} was not retrieved ({benchmark_result.error}). "
                "Relative features and the missing-session check were not invented from a stand-in index."
            )

        limitations = list(report.limitations)
        limitations.append(
            "Yahoo Finance daily bars are historical. They are not an exchange live feed."
        )
        limitations.append(
            "Returns use adjusted close where it is present. Null adjusted closes are not filled."
        )
        limitations.append(
            "The Nifty series, when retrieved from Yahoo as ^NSEI, is the price index, not the official total-return index."
        )
        if report.counts().get("zero_volume"):
            limitations.append(
                "Some equity sessions have volume 0. Those rows are stored and flagged. "
                "Index volume is not treated as share volume."
            )
        if report.counts().get("missing_session"):
            limitations.append(
                "At least one session is missing from an equity or from the benchmark. No bar was inserted to fill it."
            )
        if session_is_open(started_at, self.timezone_name):
            limitations.append(
                "This retrieval happened during the NSE cash session, so the latest daily bar may be partial."
            )

        stored_tickers = [benchmark, *tickers]
        status = _run_status(benchmark_result, ticker_results)
        self.storage.replace_bars(
            flagged,
            tickers=stored_tickers,
            benchmark_ticker=benchmark,
            run_id=run_id,
            provider=self.provider.name,
            started_at=started_at,
            status=status,
            error=None if status == "ok" else "one_or_more_symbols_failed",
            report=report,
        )
        report_path = self.storage.write_validation_report(report)

        feature_rows, feature_meta = build_market_features(
            [bar for bar in flagged if bar.ticker != benchmark],
            benchmark_bars if benchmark_result.status == "ok" and benchmark_bars else None,
            benchmark,
        )
        feature_meta["built_at"] = datetime.now(timezone.utc).isoformat()
        feature_meta["limitations"] = list(feature_meta.get("limitations", [])) + [
            item for item in limitations if "Benchmark" in item or "adjusted close" in item or "total-return" in item
        ]
        features_path = self.storage.write_feature_table(feature_rows, feature_meta)

        fetches = [_fetch(benchmark_result, True), *[_fetch(result, False) for result in ticker_results]]
        succeeded = [item.ticker for item in fetches if item.status == "ok"]
        failed = [item.ticker for item in fetches if item.status != "ok"]
        dates = [bar.bar_date for bar in flagged]
        summary = IngestionSummary(
            run_id=run_id,
            started_at=started_at,
            benchmark=fetches[0],
            tickers=fetches[1:],
            rows_stored=len(flagged),
            date_min=min(dates) if dates else None,
            date_max=max(dates) if dates else None,
            validation_issue_counts=report.counts(),
            limitations=limitations,
            catalogue_path="",
            features_path=str(features_path) if features_path else None,
            features_rows=len(feature_rows),
            succeeded=succeeded,
            failed=failed,
        )
        catalogue = _catalogue(summary, report_path, feature_meta, start, end)
        catalogue_path = self.storage.write_catalogue(catalogue)
        return summary.model_copy(update={"catalogue_path": str(catalogue_path)})


def _fetch(result: HistoryResult, is_benchmark: bool) -> TickerFetch:
    dates = [bar.bar_date for bar in result.bars]
    return TickerFetch(
        ticker=result.ticker,
        status=result.status,
        rows=len(result.bars),
        date_min=min(dates) if dates else None,
        date_max=max(dates) if dates else None,
        error=result.error,
        raw_path=result.raw_path,
        retrieved_at=result.retrieved_at,
        is_benchmark=is_benchmark,
    )


def _run_status(benchmark: HistoryResult, tickers: list[HistoryResult]) -> str:
    statuses = [benchmark.status, *[item.status for item in tickers]]
    if all(status == "ok" for status in statuses):
        return "ok"
    if any(status == "ok" for status in statuses):
        return "partial"
    return "failed"


def _catalogue(summary: IngestionSummary, report_path, feature_meta: dict, start: date, end: date) -> dict:
    retrieved = summary.started_at.isoformat()
    fields = [
        "bar_date",
        "ticker",
        "open",
        "high",
        "low",
        "close",
        "adj_close",
        "volume",
        "provider",
        "retrieved_at",
        "freshness",
        "adjustment_method",
        "source_timezone",
        "quality_flags",
    ]
    bar_dataset = {
        "dataset_id": "market.daily_bars",
        "source": "Yahoo Finance via yfinance",
        "provider": PROVIDER_NAME,
        "path": "data/processed/market/daily_bars.csv",
        "raw_path": "data/raw/market/",
        "sqlite_table": "price_bars",
        "fields": fields,
        "requested_start": start.isoformat(),
        "requested_end": end.isoformat(),
        "date_min": summary.date_min.isoformat() if summary.date_min else None,
        "date_max": summary.date_max.isoformat() if summary.date_max else None,
        "retrieved_at": retrieved,
        "row_count": summary.rows_stored,
        "tickers_succeeded": summary.succeeded,
        "tickers_failed": [
            {"ticker": item.ticker, "status": item.status, "error": item.error}
            for item in [summary.benchmark, *summary.tickers]
            if item.status != "ok"
        ],
        "validation_issue_counts": summary.validation_issue_counts,
        "validation_report": str(report_path),
        "freshness": "historical",
        "status": _run_status_from_summary(summary),
        "limitations": summary.limitations,
    }
    benchmark_rows = summary.benchmark.rows
    return {
        "generated_at": retrieved,
        "run_id": summary.run_id,
        "datasets": [
            bar_dataset,
            {
                "dataset_id": "market.benchmark",
                "source": "Yahoo Finance via yfinance",
                "provider": PROVIDER_NAME,
                "ticker": summary.benchmark.ticker,
                "path": "data/processed/market/daily_bars.csv",
                "fields": fields,
                "date_min": summary.benchmark.date_min.isoformat() if summary.benchmark.date_min else None,
                "date_max": summary.benchmark.date_max.isoformat() if summary.benchmark.date_max else None,
                "retrieved_at": summary.benchmark.retrieved_at.isoformat()
                if summary.benchmark.retrieved_at
                else None,
                "row_count": benchmark_rows,
                "status": summary.benchmark.status,
                "error": summary.benchmark.error,
                "limitations": [
                    "Retrieved separately from the equity watchlist.",
                    "Used as the missing-session calendar and the relative-return benchmark only after a successful retrieval.",
                    "^NSEI on Yahoo is the Nifty 50 price index, not the total-return index.",
                ],
            },
            {
                "dataset_id": "market.features",
                "source": "Derived from market.daily_bars",
                "provider": "signal_desk",
                "path": "data/processed/features/market_features.csv",
                "fields": feature_meta.get("columns", []),
                "date_min": summary.date_min.isoformat() if summary.date_min else None,
                "date_max": summary.date_max.isoformat() if summary.date_max else None,
                "retrieved_at": feature_meta.get("built_at"),
                "row_count": summary.features_rows,
                "benchmark_used": feature_meta.get("benchmark_used"),
                "benchmark_ticker": feature_meta.get("benchmark_ticker"),
                "status": "ok" if summary.features_rows else "empty",
                "limitations": feature_meta.get("limitations", []),
            },
            {
                "dataset_id": "market.upstox_quotes",
                "source": "Upstox Developer API v2 quotes and v3 websocket",
                "provider": "upstox",
                "path": None,
                "fields": ["instrument_key", "price", "quote_time", "retrieved_at", "freshness"],
                "retrieved_at": None,
                "row_count": 0,
                "status": "unavailable",
                "limitations": [
                    "Not part of the historical download.",
                    "Requires UPSTOX_ACCESS_TOKEN. Yahoo tickers are not Upstox instrument keys.",
                    "The v3 stream payload is Protobuf and is not decoded into prices.",
                ],
            },
        ],
    }


def _run_status_from_summary(summary: IngestionSummary) -> str:
    statuses = [summary.benchmark.status, *[item.status for item in summary.tickers]]
    if all(status == "ok" for status in statuses):
        return "ok"
    if any(status == "ok" for status in statuses):
        return "partial"
    return "failed"
