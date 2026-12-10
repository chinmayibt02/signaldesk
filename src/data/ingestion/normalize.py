"""Turn a provider table into price bars without dropping rows or filling gaps."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from src.data.providers.base import Freshness, PriceBar

try:
    import pandas as pd
except ImportError:  # Vercel slim image omits pandas
    pd = None

ADJUSTMENT_METHOD = "yahoo_chart_adjclose"
_KOLKATA_NAMES = {"Asia/Kolkata", "Asia/Calcutta"}


def parse_decimal(value: object) -> Decimal | None:
    """Parse a provider cell. Null, NaN, and non-numeric cells stay null."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if pd is not None:
        try:
            if pd.isna(value):
                return None
        except TypeError:
            pass
    if isinstance(value, float) and value != value:  # NaN
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite():
        return None
    return number


def decimal_to_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


def _column_map(frame: pd.DataFrame) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for column in frame.columns:
        key = "".join(ch for ch in str(column).lower() if ch.isalnum())
        mapping[key] = column
    return mapping


def flatten_columns(frame: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Select a single symbol when yfinance returns a column MultiIndex."""
    if not isinstance(frame.columns, pd.MultiIndex):
        return frame
    for level_index in range(frame.columns.nlevels):
        if ticker in set(frame.columns.get_level_values(level_index)):
            return frame.xs(ticker, axis=1, level=level_index)
    flattened = frame.copy()
    flattened.columns = frame.columns.get_level_values(0)
    return flattened


def session_dates(
    index: pd.Index,
    timezone_name: str,
) -> tuple[list[date], str | None, list[str]]:
    """Map provider timestamps to exchange-local session dates.

    Naive timestamps are not assigned a zone. Aware timestamps are converted
    to the exchange zone. Either case is reported when it is not already that zone.
    """
    flags: list[str] = []
    zone = ZoneInfo(timezone_name)
    tz = getattr(index, "tz", None)
    source_name = None if tz is None else str(tz)
    if tz is None:
        flags.append("inconsistent_timezone")
        dates = [pd.Timestamp(value).date() for value in index]
        return dates, source_name, flags
    if source_name not in _KOLKATA_NAMES:
        flags.append("inconsistent_timezone")
    converted = pd.DatetimeIndex(index).tz_convert(zone)
    dates = [pd.Timestamp(value).date() for value in converted]
    return dates, source_name, flags


def normalize_ohlcv_frame(
    frame: pd.DataFrame,
    *,
    ticker: str,
    provider: str,
    retrieved_at: datetime,
    freshness: Freshness,
    adjustment_method: str | None,
    timezone_name: str,
    raw_path: str | None,
) -> list[PriceBar]:
    """Normalize a downloaded table. Every input row becomes one bar."""
    table = flatten_columns(frame, ticker)
    if table.empty:
        return []
    columns = _column_map(table)
    dates, source_tz, tz_flags = session_dates(table.index, timezone_name)
    bars: list[PriceBar] = []
    for position, (_, row) in enumerate(table.iterrows()):
        def cell(key: str, current_row=row) -> Decimal | None:
            column = columns.get(key)
            if column is None:
                return None
            return parse_decimal(current_row[column])

        bars.append(
            PriceBar(
                ticker=ticker,
                bar_date=dates[position],
                open=cell("open"),
                high=cell("high"),
                low=cell("low"),
                close=cell("close"),
                adj_close=cell("adjclose"),
                volume=cell("volume"),
                provider=provider,
                retrieved_at=retrieved_at,
                freshness=freshness,
                adjustment_method=adjustment_method if columns.get("adjclose") else None,
                source_timezone=source_tz,
                quality_flags=list(tz_flags),
                raw_path=raw_path,
            )
        )
    return bars
