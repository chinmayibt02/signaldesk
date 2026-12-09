"""Optional Upstox quotes and the V3 market-data WebSocket.

Historical research does not call this provider. With no access token the
methods return unavailable and do not open a connection.

Quote snapshots use the named REST fields. The V3 stream is Protobuf. This
client can connect and subscribe, and it records each frame's arrival time.
It does not decode Protobuf into prices, because a guessed schema would
invent quotes.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import requests

from src.data.ingestion.normalize import parse_decimal
from src.data.providers.base import (
    Freshness,
    HistoryRequest,
    HistoryResult,
    ProviderStatus,
    QuoteSnapshot,
    StreamTick,
)

PROVIDER_NAME = "upstox"
QUOTE_URL = "https://api.upstox.com/v2/market-quote/quotes"
STREAM_URL = "wss://api.upstox.com/v3/feed/market-data-feed"


class UpstoxProvider:
    name = PROVIDER_NAME

    def __init__(
        self,
        access_token: str = "",
        api_key: str = "",
        api_secret: str = "",
        redirect_uri: str = "",
        session: requests.Session | None = None,
        timeout_seconds: float = 20,
    ) -> None:
        self.access_token = access_token.strip()
        self.api_key = api_key.strip()
        self.api_secret = api_secret.strip()
        self.redirect_uri = redirect_uri.strip()
        self.session = session or requests.Session()
        self.timeout_seconds = timeout_seconds

    def status(self) -> ProviderStatus:
        now = datetime.now(timezone.utc)
        if not self.access_token:
            return ProviderStatus(
                provider=self.name,
                available=False,
                freshness=Freshness.UNAVAILABLE,
                detail="credentials_absent",
                checked_at=now,
            )
        return ProviderStatus(
            provider=self.name,
            available=True,
            freshness=Freshness.LIVE,
            detail="access_token_present",
            checked_at=now,
        )

    def fetch_history(self, request: HistoryRequest) -> HistoryResult:
        """Historical bars stay on Yahoo Finance.

        Upstox candle history needs an instrument key and a token. This method
        does not convert a Yahoo ticker into an instrument key.
        """
        now = datetime.now(timezone.utc)
        if not self.access_token:
            detail = "credentials_absent"
        else:
            detail = "historical_bars_use_yahoo_finance"
        return HistoryResult(
            ticker=request.ticker,
            status="unavailable",
            bars=[],
            error=detail,
            retrieved_at=now,
            requested_start=request.start,
            requested_end=request.end,
        )

    def fetch_quote(self, instrument_key: str) -> QuoteSnapshot:
        """Full market quote. `instrument_key` is an Upstox key, not a Yahoo ticker."""
        retrieved_at = datetime.now(timezone.utc)
        if not self.access_token:
            return self._unavailable(instrument_key, retrieved_at, "credentials_absent")
        try:
            response = self.session.get(
                QUOTE_URL,
                params={"instrument_key": instrument_key},
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {self.access_token}",
                },
                timeout=self.timeout_seconds,
            )
        except requests.RequestException as exc:
            return self._unavailable(instrument_key, retrieved_at, f"request_failed:{type(exc).__name__}")
        if response.status_code in {401, 403}:
            return self._unavailable(instrument_key, retrieved_at, "authentication_failed")
        if response.status_code == 429:
            return self._unavailable(instrument_key, retrieved_at, "rate_limited")
        if response.status_code != 200:
            return self._unavailable(instrument_key, retrieved_at, f"http_{response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            return self._unavailable(instrument_key, retrieved_at, "invalid_json")
        if payload.get("status") != "success":
            return self._unavailable(instrument_key, retrieved_at, "quote_rejected")
        parsed = _parse_quote_payload(payload.get("data"))
        if parsed is None:
            return self._unavailable(instrument_key, retrieved_at, "quote_fields_missing")
        price, quote_time, ohlc, symbol = parsed
        if price is None or quote_time is None:
            return QuoteSnapshot(
                ticker=symbol or instrument_key,
                instrument_key=instrument_key,
                available=price is not None,
                price=price,
                quote_time=quote_time,
                retrieved_at=retrieved_at,
                provider=self.name,
                freshness=Freshness.STALE,
                detail="price_without_exchange_timestamp" if price is not None else "quote_fields_missing",
                ohlc=ohlc,
            )
        return QuoteSnapshot(
            ticker=symbol or instrument_key,
            instrument_key=instrument_key,
            available=True,
            price=price,
            quote_time=quote_time,
            retrieved_at=retrieved_at,
            provider=self.name,
            freshness=Freshness.LIVE,
            detail="upstox_full_market_quote",
            ohlc=ohlc,
        )

    def stream(
        self,
        instrument_keys: list[str],
        *,
        max_messages: int = 1,
        timeout_seconds: float = 5,
    ) -> list[StreamTick]:
        """Subscribe to the V3 feed and record frame arrival times.

        Prices stay null. The feed body is Protobuf and is not decoded here.
        """
        received_at = datetime.now(timezone.utc)
        if not self.access_token:
            return [
                StreamTick(
                    provider=self.name,
                    available=False,
                    received_at=received_at,
                    freshness=Freshness.UNAVAILABLE,
                    detail="credentials_absent",
                )
            ]
        if not instrument_keys:
            return [
                StreamTick(
                    provider=self.name,
                    available=False,
                    received_at=received_at,
                    freshness=Freshness.UNAVAILABLE,
                    detail="instrument_key_required",
                )
            ]
        try:
            from websockets.sync.client import connect
        except ImportError:
            return [
                StreamTick(
                    provider=self.name,
                    available=False,
                    received_at=received_at,
                    freshness=Freshness.UNAVAILABLE,
                    detail="websocket_client_unavailable",
                )
            ]
        subscription = {
            "guid": uuid.uuid4().hex,
            "method": "sub",
            "data": {"mode": "ltpc", "instrumentKeys": instrument_keys},
        }
        ticks: list[StreamTick] = []
        try:
            with connect(
                STREAM_URL,
                additional_headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Accept": "*/*",
                },
                open_timeout=timeout_seconds,
            ) as socket:
                socket.send(json.dumps(subscription).encode("utf-8"))
                for _ in range(max_messages):
                    frame = socket.recv(timeout=timeout_seconds)
                    arrived = datetime.now(timezone.utc)
                    payload = frame if isinstance(frame, bytes) else str(frame).encode("utf-8")
                    ticks.append(
                        StreamTick(
                            provider=self.name,
                            instrument_key=instrument_keys[0],
                            available=True,
                            received_at=arrived,
                            quote_time=None,
                            price=None,
                            freshness=Freshness.LIVE,
                            detail="protobuf_payload_not_decoded",
                            payload_bytes=len(payload),
                        )
                    )
        except Exception as exc:
            detail = "authentication_failed" if _auth_failed(exc) else f"stream_failed:{type(exc).__name__}"
            ticks.append(
                StreamTick(
                    provider=self.name,
                    instrument_key=instrument_keys[0],
                    available=False,
                    received_at=datetime.now(timezone.utc),
                    freshness=Freshness.UNAVAILABLE,
                    detail=detail,
                )
            )
        return ticks

    def _unavailable(self, instrument_key: str, retrieved_at: datetime, detail: str) -> QuoteSnapshot:
        return QuoteSnapshot(
            ticker=instrument_key,
            instrument_key=instrument_key,
            available=False,
            retrieved_at=retrieved_at,
            provider=self.name,
            freshness=Freshness.UNAVAILABLE,
            detail=detail,
        )


def _parse_quote_payload(
    data: Any,
) -> tuple[Decimal | None, datetime | None, dict[str, Decimal] | None, str | None] | None:
    if not isinstance(data, dict):
        return None
    for value in data.values():
        if not isinstance(value, dict) or "last_price" not in value:
            continue
        price = parse_decimal(value.get("last_price"))
        quote_time = _millis_to_utc(value.get("timestamp"))
        ohlc_raw = value.get("ohlc") if isinstance(value.get("ohlc"), dict) else {}
        ohlc = {
            key: parsed
            for key in ("open", "high", "low", "close")
            if (parsed := parse_decimal(ohlc_raw.get(key))) is not None
        }
        symbol = value.get("symbol")
        return price, quote_time, ohlc or None, symbol if isinstance(symbol, str) else None
    return None


def _millis_to_utc(value: object) -> datetime | None:
    if value is None:
        return None
    try:
        millis = int(str(value))
    except (TypeError, ValueError):
        return None
    if millis < 10**12:
        return None
    return datetime.fromtimestamp(millis / 1000, tz=timezone.utc)


def _auth_failed(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(token in text for token in ("401", "403", "unauthorized", "forbidden", "authentication"))
