"""Point-in-time features and the 20-session outperform label.

A feature on date t uses prices on or before t. The label uses the later price
and is never copied into the feature vector.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from statistics import pstdev

from pydantic import BaseModel, Field

from src.data.providers.base import PriceBar

FEATURE_NAMES = (
    "ret_1",
    "ret_5",
    "ret_20",
    "ret_60",
    "vol_20",
    "price_over_sma_20",
    "volume_change_20",
    "rel_ret_20",
    "drawdown_60",
)


class Sample(BaseModel):
    company_id: str
    prediction_date: date
    features: dict[str, float]
    label: int | None = None
    label_end: date | None = None


class DatasetBuild(BaseModel):
    status: str
    reason: str
    samples: list[Sample] = Field(default_factory=list)
    labelled_rows: int = 0
    dropped_incomplete: int = 0


def build_dataset(
    bars: list[PriceBar],
    benchmark_bars: list[PriceBar],
    company_id: str,
    *,
    horizon: int = 20,
    lookback: int = 60,
) -> DatasetBuild:
    if not benchmark_bars:
        return DatasetBuild(status="insufficient", reason="Benchmark bars are missing. No target was constructed.")
    stock = _ordered(bars, company_id)
    benchmark = _ordered(benchmark_bars, None)
    if len(stock) <= lookback:
        return DatasetBuild(
            status="insufficient",
            reason=f"Only {len(stock)} stock sessions are stored. Lookback is {lookback}.",
        )
    bench_close = {bar.bar_date: bar.adj_close for bar in benchmark}
    samples: list[Sample] = []
    dropped = 0
    for index in range(lookback, len(stock)):
        window = stock[: index + 1]
        features = _features(window, bench_close)
        if features is None:
            dropped += 1
            continue
        label, label_end = _label(stock, index, bench_close, horizon)
        samples.append(
            Sample(
                company_id=company_id,
                prediction_date=stock[index].bar_date,
                features=features,
                label=label,
                label_end=label_end,
            )
        )
    labelled = sum(1 for sample in samples if sample.label is not None)
    if labelled == 0:
        return DatasetBuild(
            status="insufficient",
            reason="The forward return against the benchmark could not be labelled for any session.",
            samples=samples,
            dropped_incomplete=dropped,
        )
    return DatasetBuild(
        status="ok",
        reason="",
        samples=samples,
        labelled_rows=labelled,
        dropped_incomplete=dropped,
    )


def _ordered(bars: list[PriceBar], ticker: str | None) -> list[PriceBar]:
    chosen = bars if ticker is None else [bar for bar in bars if bar.ticker == ticker]
    return sorted(chosen, key=lambda bar: bar.bar_date)


def _features(window: list[PriceBar], bench_close: dict[date, Decimal | None]) -> dict[str, float] | None:
    closes = [bar.adj_close for bar in window]
    volumes = [bar.volume for bar in window]
    index = len(window) - 1
    values = {
        "ret_1": _return(closes, index, 1),
        "ret_5": _return(closes, index, 5),
        "ret_20": _return(closes, index, 20),
        "ret_60": _return(closes, index, 60),
        "vol_20": _volatility(closes, index, 20),
        "price_over_sma_20": _sma_distance(closes, index, 20),
        "volume_change_20": _return(volumes, index, 20),
        "rel_ret_20": _relative(window, bench_close, 20),
        "drawdown_60": _drawdown(closes, 60),
    }
    if any(value is None for value in values.values()):
        return None
    return {key: float(value) for key, value in values.items() if value is not None}


def _label(
    stock: list[PriceBar],
    index: int,
    bench_close: dict[date, Decimal | None],
    horizon: int,
) -> tuple[int | None, date | None]:
    if index + horizon >= len(stock):
        return None, None
    end = stock[index + horizon]
    start = stock[index]
    stock_return = _change(end.adj_close, start.adj_close)
    bench_return = _change(bench_close.get(end.bar_date), bench_close.get(start.bar_date))
    if stock_return is None or bench_return is None:
        return None, end.bar_date
    return int(stock_return > bench_return), end.bar_date


def _relative(window: list[PriceBar], bench_close: dict[date, Decimal | None], lookback: int) -> float | None:
    stock_return = _return([bar.adj_close for bar in window], len(window) - 1, lookback)
    if stock_return is None or len(window) <= lookback:
        return None
    end = window[-1].bar_date
    start = window[-1 - lookback].bar_date
    bench_return = _as_float(_change(bench_close.get(end), bench_close.get(start)))
    if bench_return is None:
        return None
    return stock_return - bench_return


def _return(values: list[Decimal | None], index: int, window: int) -> float | None:
    if index < window:
        return None
    return _as_float(_change(values[index], values[index - window]))


def _volatility(closes: list[Decimal | None], index: int, window: int) -> float | None:
    returns: list[float] = []
    start = index - window + 1
    if start < 1:
        return None
    for cursor in range(start, index + 1):
        value = _change(closes[cursor], closes[cursor - 1])
        if value is None:
            return None
        returns.append(float(value))
    if len(returns) < 2:
        return None
    return float(pstdev(returns))


def _sma_distance(closes: list[Decimal | None], index: int, window: int) -> float | None:
    if index + 1 < window:
        return None
    chunk = closes[index - window + 1 : index + 1]
    if any(value is None for value in chunk):
        return None
    present = [value for value in chunk if value is not None]
    average = sum(present, Decimal(0)) / Decimal(window)
    if average == 0 or closes[index] is None:
        return None
    return float(closes[index] / average)


def _drawdown(closes: list[Decimal | None], window: int) -> float | None:
    chunk = closes[-window:]
    peak: Decimal | None = None
    worst: float | None = None
    for price in chunk:
        if price is None:
            return None
        peak = price if peak is None or price > peak else peak
        if peak == 0:
            return None
        change = float((price / peak) - Decimal(1))
        worst = change if worst is None or change < worst else worst
    return worst


def _change(current: Decimal | None, previous: Decimal | None) -> Decimal | None:
    if current is None or previous is None or previous == 0:
        return None
    return (current / previous) - Decimal(1)


def _as_float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)
