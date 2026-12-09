"""Yahoo Finance historical prices via yfinance.

Daily bars are stored as historical. A quote taken from those bars is delayed.
This provider never labels Yahoo data as a live exchange feed, and it requests
unrepaired prices so missing sessions stay missing.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from src.data.ingestion.normalize import ADJUSTMENT_METHOD, normalize_ohlcv_frame
from src.data.providers.base import (
    Freshness,
    HistoryRequest,
    HistoryResult,
    PriceBar,
    ProviderStatus,
    QuoteSnapshot,
)
from src.data.storage.market_storage import safe_ticker, stamp_for_filename

PROVIDER_NAME = "yahoo_finance"


def _transient(exc: BaseException) -> bool:
    name = type(exc).__name__
    text = str(exc).lower()
    if name in {"YFRateLimitError"} or "rate limit" in text or "too many requests" in text or "429" in text:
        return True
    return isinstance(exc, (TimeoutError, ConnectionError, OSError))


class YahooFinanceProvider:
    name = PROVIDER_NAME

    def __init__(self, raw_dir: Path, timezone_name: str = "Asia/Kolkata") -> None:
        self.raw_dir = raw_dir
        self.timezone_name = timezone_name

    def status(self) -> ProviderStatus:
        return ProviderStatus(
            provider=self.name,
            available=True,
            freshness=Freshness.HISTORICAL,
            detail="daily_bars_are_historical_quotes_are_delayed",
            checked_at=datetime.now(timezone.utc),
        )

    def fetch_history(self, request: HistoryRequest) -> HistoryResult:
        retrieved_at = datetime.now(timezone.utc)
        if request.interval != "1d":
            return self._failed(request, retrieved_at, f"unsupported_interval:{request.interval}")
        try:
            frame = self._download(request.ticker, request.start, request.end)
        except Exception as exc:  # provider boundary: keep one ticker from aborting the run
            path = self._write_error(request, retrieved_at, str(exc))
            kind = "unavailable" if _looks_missing(exc) else "failed"
            return HistoryResult(
                ticker=request.ticker,
                status=kind,
                bars=[],
                error=f"{type(exc).__name__}: {exc}",
                raw_path=str(path),
                retrieved_at=retrieved_at,
                requested_start=request.start,
                requested_end=request.end,
            )
        if frame is None or frame.empty:
            path = self._write_error(request, retrieved_at, "empty_response")
            return HistoryResult(
                ticker=request.ticker,
                status="unavailable",
                bars=[],
                error="symbol_unavailable",
                raw_path=str(path),
                retrieved_at=retrieved_at,
                requested_start=request.start,
                requested_end=request.end,
            )
        raw_path = self._write_frame(request, retrieved_at, frame)
        source_tz = None if getattr(frame.index, "tz", None) is None else str(frame.index.tz)
        try:
            bars = normalize_ohlcv_frame(
                frame,
                ticker=request.ticker,
                provider=self.name,
                retrieved_at=retrieved_at,
                freshness=Freshness.HISTORICAL,
                adjustment_method=ADJUSTMENT_METHOD,
                timezone_name=self.timezone_name,
                raw_path=str(raw_path),
            )
        except Exception as exc:
            path = self._write_error(request, retrieved_at, f"normalize_failed:{exc}")
            return HistoryResult(
                ticker=request.ticker,
                status="failed",
                bars=[],
                error=f"normalize_failed:{type(exc).__name__}: {exc}",
                raw_path=str(path),
                retrieved_at=retrieved_at,
                requested_start=request.start,
                requested_end=request.end,
                source_timezone=source_tz,
            )
        return HistoryResult(
            ticker=request.ticker,
            status="ok" if bars else "unavailable",
            bars=bars,
            error=None if bars else "symbol_unavailable",
            raw_path=str(raw_path),
            retrieved_at=retrieved_at,
            requested_start=request.start,
            requested_end=request.end,
            source_timezone=source_tz,
        )

    def fetch_quote(self, ticker: str) -> QuoteSnapshot:
        """Latest daily close. This is delayed data, not an exchange tick."""
        retrieved_at = datetime.now(timezone.utc)
        local_today = retrieved_at.astimezone(ZoneInfo(self.timezone_name)).date()
        history = self.fetch_history(
            HistoryRequest(ticker=ticker, start=local_today - timedelta(days=10), end=local_today)
        )
        chosen: tuple[PriceBar, Decimal] | None = None
        for bar in reversed(history.bars):
            price = bar.close if bar.close is not None else bar.adj_close
            if price is not None:
                chosen = (bar, price)
                break
        if history.status != "ok" or chosen is None:
            return QuoteSnapshot(
                ticker=ticker,
                available=False,
                retrieved_at=retrieved_at,
                provider=self.name,
                freshness=Freshness.UNAVAILABLE,
                detail=history.error or "quote_unavailable",
            )
        bar, price = chosen
        return QuoteSnapshot(
            ticker=ticker,
            available=True,
            price=price,
            quote_time=None,
            retrieved_at=retrieved_at,
            provider=self.name,
            freshness=Freshness.DELAYED,
            detail=f"yahoo_daily_close bar_date={bar.bar_date.isoformat()} not_exchange_live",
        )

    @retry(
        retry=retry_if_exception(_transient),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def _download(self, ticker: str, start: date, end: date) -> pd.DataFrame:
        # yfinance treats `end` as exclusive. `repair` would invent fills; leave it off.
        return yf.Ticker(ticker).history(
            start=start.isoformat(),
            end=(end + timedelta(days=1)).isoformat(),
            interval="1d",
            auto_adjust=False,
            actions=False,
            repair=False,
            prepost=False,
        )

    def _write_frame(self, request: HistoryRequest, retrieved_at: datetime, frame: pd.DataFrame) -> Path:
        directory = self.raw_dir / safe_ticker(request.ticker)
        directory.mkdir(parents=True, exist_ok=True)
        stamp = stamp_for_filename(retrieved_at)
        path = directory / f"{stamp}.csv"
        frame.to_csv(path)
        meta = {
            "provider": self.name,
            "ticker": request.ticker,
            "retrieved_at": retrieved_at.isoformat(),
            "requested_start": request.start.isoformat(),
            "requested_end": request.end.isoformat(),
            "yfinance_end_exclusive": (request.end + timedelta(days=1)).isoformat(),
            "interval": request.interval,
            "auto_adjust": False,
            "repair": False,
            "columns": [str(column) for column in frame.columns],
            "index_timezone": None if getattr(frame.index, "tz", None) is None else str(frame.index.tz),
            "row_count": int(len(frame)),
        }
        path.with_suffix(".meta.json").write_text(
            _json(meta),
            encoding="utf-8",
        )
        return path

    def _write_error(self, request: HistoryRequest, retrieved_at: datetime, message: str) -> Path:
        directory = self.raw_dir / safe_ticker(request.ticker)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{stamp_for_filename(retrieved_at)}.error.json"
        path.write_text(
            _json(
                {
                    "provider": self.name,
                    "ticker": request.ticker,
                    "retrieved_at": retrieved_at.isoformat(),
                    "requested_start": request.start.isoformat(),
                    "requested_end": request.end.isoformat(),
                    "error": message,
                }
            ),
            encoding="utf-8",
        )
        return path

    def _failed(self, request: HistoryRequest, retrieved_at: datetime, message: str) -> HistoryResult:
        path = self._write_error(request, retrieved_at, message)
        return HistoryResult(
            ticker=request.ticker,
            status="failed",
            bars=[],
            error=message,
            raw_path=str(path),
            retrieved_at=retrieved_at,
            requested_start=request.start,
            requested_end=request.end,
        )


def _looks_missing(exc: BaseException) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(token in text for token in ("not found", "404", "no data", "possibly delisted", "quote not found"))


def _json(payload: dict) -> str:
    import json

    return json.dumps(payload, indent=2, sort_keys=True)


def session_is_open(moment: datetime, timezone_name: str = "Asia/Kolkata") -> bool:
    local = moment.astimezone(ZoneInfo(timezone_name))
    if local.weekday() >= 5:
        return False
    current = local.time()
    return time(9, 15) <= current <= time(15, 30)

