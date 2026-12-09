"""Trailing market features.

A value on session t uses only bars on or before t. Adjusted closes that are
null stay null. Nothing is forward-filled. Relative return is computed only
when benchmark bars were actually retrieved.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from statistics import stdev

from src.data.ingestion.normalize import decimal_to_text
from src.data.providers.base import PriceBar

FEATURE_COLUMNS = (
    "ret_5",
    "ret_10",
    "ret_20",
    "ret_60",
    "vol_20",
    "vol_60",
    "sma_20",
    "sma_60",
    "price_over_sma_20",
    "price_over_sma_60",
    "volume_change_20",
    "rel_ret_20",
)


def build_market_features(
    bars: list[PriceBar],
    benchmark_bars: list[PriceBar] | None,
    benchmark_ticker: str,
) -> tuple[list[dict[str, str]], dict]:
    grouped: dict[str, list[PriceBar]] = defaultdict(list)
    for bar in bars:
        grouped[bar.ticker].append(bar)
    for rows in grouped.values():
        rows.sort(key=lambda bar: bar.bar_date)

    benchmark_returns: dict[date, Decimal | None] = {}
    benchmark_used = False
    if benchmark_bars:
        ordered = sorted(benchmark_bars, key=lambda bar: bar.bar_date)
        benchmark_returns = {
            bar_date: value
            for bar_date, value in zip(
                [bar.bar_date for bar in ordered],
                _trailing_return([bar.adj_close for bar in ordered], 20),
                strict=True,
            )
        }
        benchmark_used = True

    rows: list[dict[str, str]] = []
    for ticker, series in sorted(grouped.items()):
        closes = [bar.adj_close for bar in series]
        volumes = [bar.volume for bar in series]
        daily = _daily_returns(closes)
        returns = {window: _trailing_return(closes, window) for window in (5, 10, 20, 60)}
        vols = {window: _rolling_std(daily, window) for window in (20, 60)}
        smas = {window: _rolling_mean(closes, window) for window in (20, 60)}
        volume_change = _trailing_return(volumes, 20)
        for index, bar in enumerate(series):
            rel = None
            if benchmark_used and ticker != benchmark_ticker:
                stock_ret = returns[20][index]
                bench_ret = benchmark_returns.get(bar.bar_date)
                if stock_ret is not None and bench_ret is not None:
                    rel = stock_ret - bench_ret
            sma_20 = smas[20][index]
            sma_60 = smas[60][index]
            row = {
                "ticker": ticker,
                "bar_date": bar.bar_date.isoformat(),
                "adj_close": decimal_to_text(bar.adj_close) or "",
                "ret_5": _text(returns[5][index]),
                "ret_10": _text(returns[10][index]),
                "ret_20": _text(returns[20][index]),
                "ret_60": _text(returns[60][index]),
                "vol_20": _text(vols[20][index]),
                "vol_60": _text(vols[60][index]),
                "sma_20": _text(sma_20),
                "sma_60": _text(sma_60),
                "price_over_sma_20": _text(_ratio(bar.adj_close, sma_20)),
                "price_over_sma_60": _text(_ratio(bar.adj_close, sma_60)),
                "volume_change_20": _text(volume_change[index]),
                "rel_ret_20": _text(rel),
                "benchmark_ticker": benchmark_ticker if benchmark_used else "",
            }
            rows.append(row)
    meta = {
        "benchmark_ticker": benchmark_ticker if benchmark_used else None,
        "benchmark_used": benchmark_used,
        "row_count": len(rows),
        "point_in_time": "features on bar_date use only bars on or before that date",
        "null_policy": "null adjusted closes and incomplete windows stay null",
        "columns": ["ticker", "bar_date", "adj_close", *FEATURE_COLUMNS, "benchmark_ticker"],
        "limitations": [],
    }
    if not benchmark_used:
        meta["limitations"].append(
            "rel_ret_20 is null because benchmark bars were not retrieved."
        )
    return rows, meta


def _daily_returns(values: list[Decimal | None]) -> list[Decimal | None]:
    returns: list[Decimal | None] = [None]
    for index in range(1, len(values)):
        returns.append(_change(values[index], values[index - 1]))
    return returns


def _trailing_return(values: list[Decimal | None], window: int) -> list[Decimal | None]:
    result: list[Decimal | None] = [None] * len(values)
    for index in range(window, len(values)):
        result[index] = _change(values[index], values[index - window])
    return result


def _rolling_mean(values: list[Decimal | None], window: int) -> list[Decimal | None]:
    result: list[Decimal | None] = [None] * len(values)
    for index in range(window - 1, len(values)):
        window_values = values[index - window + 1 : index + 1]
        if any(value is None for value in window_values):
            continue
        present = [value for value in window_values if value is not None]
        result[index] = sum(present, Decimal(0)) / Decimal(window)
    return result


def _rolling_std(values: list[Decimal | None], window: int) -> list[Decimal | None]:
    result: list[Decimal | None] = [None] * len(values)
    if window < 2:
        return result
    for index in range(window - 1, len(values)):
        window_values = values[index - window + 1 : index + 1]
        if any(value is None for value in window_values) or len(window_values) < 2:
            continue
        present = [value for value in window_values if value is not None]
        result[index] = Decimal(str(stdev(present)))
    return result


def _change(current: Decimal | None, previous: Decimal | None) -> Decimal | None:
    if current is None or previous is None or previous == 0:
        return None
    return (current / previous) - Decimal(1)


def _ratio(price: Decimal | None, average: Decimal | None) -> Decimal | None:
    if price is None or average is None or average == 0:
        return None
    return price / average


def _text(value: Decimal | None) -> str:
    if value is None:
        return ""
    return format(value, "f")
