"""Company-scoped inputs for one research run.

The packet contains that company's passages and computed market figures only.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from src.data.features.market_features import build_market_features
from src.data.providers.base import PriceBar
from src.evidence.ledger import EvidenceLedger
from src.evidence.models import EvidenceRecord
from src.evidence.retrieval import EvidenceRetriever


class ResearchContext(BaseModel):
    company_id: str
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    metrics: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    freshness: str


def build_context(
    ledger: EvidenceLedger,
    company_id: str,
    bars: list[PriceBar],
    benchmark_bars: list[PriceBar] | None,
    *,
    benchmark_ticker: str,
    limit: int = 8,
) -> ResearchContext:
    retriever = EvidenceRetriever(ledger)
    ranked = retriever.search(
        "revenue profit margin cash debt risk growth outlook",
        company_id=company_id,
        limit=limit,
    )
    evidence = [item for item, _score in ranked]
    if not evidence:
        evidence = ledger.find_by_company(company_id)[:limit]
    metrics, limitations, freshness = _metrics(company_id, bars, benchmark_bars, benchmark_ticker)
    return ResearchContext(
        company_id=company_id,
        evidence=evidence,
        metrics=metrics,
        limitations=limitations,
        freshness=freshness,
    )


def _metrics(
    company_id: str,
    bars: list[PriceBar],
    benchmark_bars: list[PriceBar] | None,
    benchmark_ticker: str,
) -> tuple[dict[str, str], list[str], str]:
    series = sorted((bar for bar in bars if bar.ticker == company_id), key=lambda bar: bar.bar_date)
    limitations: list[str] = []
    if not series:
        return {}, ["No stored price bars for this company."], "no price bars"
    last = series[-1]
    payload = {
        "last_session": last.bar_date.isoformat(),
        "last_close": _decimal(last.close),
        "last_adj_close": _decimal(last.adj_close),
        "last_volume": _decimal(last.volume),
    }
    closes = [bar.adj_close for bar in series]
    payload["ret_1"] = _decimal(_change(closes[-1], closes[-2] if len(closes) > 1 else None))
    payload["drawdown_from_peak"] = _decimal(_drawdown(closes))
    combined = list(series)
    if benchmark_bars:
        combined.extend(benchmark_bars)
    feature_rows, meta = build_market_features(combined, benchmark_bars, benchmark_ticker)
    latest = [row for row in feature_rows if row["ticker"] == company_id]
    if latest:
        row = latest[-1]
        for column in (
            "ret_5",
            "ret_10",
            "ret_20",
            "ret_60",
            "vol_20",
            "vol_60",
            "price_over_sma_20",
            "price_over_sma_60",
            "volume_change_20",
            "rel_ret_20",
        ):
            payload[column] = row.get(column) or ""
    limitations.extend(meta.get("limitations", []))
    if not benchmark_bars:
        limitations.append("Benchmark bars were not supplied. Relative return is unavailable.")
    missing = [name for name, value in payload.items() if not value]
    if missing:
        limitations.append("Unavailable market figures: " + ", ".join(missing) + ".")
    freshness = f"latest stored session {last.bar_date.isoformat()} freshness {last.freshness.value}"
    return {key: value for key, value in payload.items() if value}, limitations, freshness


def _change(current: Decimal | None, previous: Decimal | None) -> Decimal | None:
    if current is None or previous is None or previous == 0:
        return None
    return (current / previous) - Decimal(1)


def _drawdown(closes: list[Decimal | None]) -> Decimal | None:
    peak: Decimal | None = None
    worst: Decimal | None = None
    for price in closes:
        if price is None:
            continue
        peak = price if peak is None or price > peak else peak
        if peak == 0:
            continue
        change = (price / peak) - Decimal(1)
        worst = change if worst is None or change < worst else worst
    return worst


def _decimal(value: Decimal | None) -> str:
    if value is None:
        return ""
    return format(value, "f")


def evidence_corpus(evidence: list[EvidenceRecord]) -> str:
    return "\n".join(item.text for item in evidence)


def metric_corpus(metrics: dict[str, str]) -> str:
    return "\n".join(f"{key} {value}" for key, value in metrics.items())


def as_of_from_bars(bars: list[PriceBar], company_id: str) -> date | None:
    dates = [bar.bar_date for bar in bars if bar.ticker == company_id]
    return max(dates) if dates else None
