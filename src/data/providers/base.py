"""Shared market-data types.

Providers return these records. They do not fill missing prices.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal, Protocol

from pydantic import BaseModel, Field


class Freshness(str, Enum):
    HISTORICAL = "historical"
    DELAYED = "delayed"
    LIVE = "live"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


class ProviderStatus(BaseModel):
    provider: str
    available: bool
    freshness: Freshness
    detail: str
    checked_at: datetime


class PriceBar(BaseModel):
    ticker: str
    bar_date: date
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    adj_close: Decimal | None = None
    volume: Decimal | None = None
    provider: str
    retrieved_at: datetime
    freshness: Freshness
    adjustment_method: str | None = None
    source_timezone: str | None = None
    quality_flags: list[str] = Field(default_factory=list)
    raw_path: str | None = None


class HistoryRequest(BaseModel):
    ticker: str
    start: date
    end: date
    interval: Literal["1d"] = "1d"


class HistoryResult(BaseModel):
    ticker: str
    status: Literal["ok", "unavailable", "failed"]
    bars: list[PriceBar]
    error: str | None = None
    raw_path: str | None = None
    retrieved_at: datetime
    requested_start: date
    requested_end: date
    source_timezone: str | None = None


class QuoteSnapshot(BaseModel):
    ticker: str
    instrument_key: str | None = None
    available: bool
    price: Decimal | None = None
    quote_time: datetime | None = None
    retrieved_at: datetime
    provider: str
    freshness: Freshness
    detail: str
    ohlc: dict[str, Decimal] | None = None


class StreamTick(BaseModel):
    provider: str
    instrument_key: str | None = None
    available: bool
    received_at: datetime
    quote_time: datetime | None = None
    price: Decimal | None = None
    freshness: Freshness
    detail: str
    payload_bytes: int = 0


class MarketDataProvider(Protocol):
    name: str

    def status(self) -> ProviderStatus: ...

    def fetch_history(self, request: HistoryRequest) -> HistoryResult: ...

    def fetch_quote(self, ticker: str) -> QuoteSnapshot: ...
