"""Validate normalized bars. Problematic rows are flagged and kept."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel, Field

from src.data.providers.base import PriceBar

STALE_AFTER_DAYS = 5
INSUFFICIENT_SPAN_DAYS = 365 * 4


class ValidationIssue(BaseModel):
    code: str
    ticker: str | None = None
    bar_date: date | None = None
    detail: str
    row_payload: dict[str, str] | None = None


class ValidationReport(BaseModel):
    rows_in: int
    rows_out: int
    issues: list[ValidationIssue] = Field(default_factory=list)
    missing_session_check: str
    limitations: list[str] = Field(default_factory=list)

    def counts(self) -> dict[str, int]:
        return dict(Counter(issue.code for issue in self.issues))


def validate_bars(
    bars: list[PriceBar],
    *,
    benchmark_bars: list[PriceBar] | None,
    benchmark_ticker: str,
    requested_start: date,
    as_of: datetime,
    history_years: int,
) -> tuple[list[PriceBar], ValidationReport]:
    """Return the same rows, with quality flags, plus a report.

    Missing sessions are reported against the benchmark calendar when that
    series was actually retrieved. They are not inserted as bars.
    """
    flagged = [_flag_row(bar, benchmark_ticker=benchmark_ticker) for bar in bars]
    issues: list[ValidationIssue] = []
    for bar in flagged:
        for code in bar.quality_flags:
            if code == "inconsistent_timezone":
                continue
            issues.append(
                ValidationIssue(
                    code=code,
                    ticker=bar.ticker,
                    bar_date=bar.bar_date,
                    detail=_row_detail(code, bar),
                    row_payload=_payload(bar),
                )
            )

    issues.extend(_duplicate_issues(flagged))
    issues.extend(_timezone_issues(flagged))
    issues.extend(_coverage_issues(flagged, requested_start, as_of, history_years))

    limitations: list[str] = []
    if benchmark_bars:
        issues.extend(_session_gap_issues(flagged, benchmark_bars, benchmark_ticker))
        gap_check = "compared_with_retrieved_benchmark"
    else:
        gap_check = "not_run_benchmark_missing"
        limitations.append(
            "Missing-session check was not run because benchmark retrieval did not return bars."
        )

    report = ValidationReport(
        rows_in=len(bars),
        rows_out=len(flagged),
        issues=issues,
        missing_session_check=gap_check,
        limitations=limitations,
    )
    return flagged, report


def _flag_row(bar: PriceBar, benchmark_ticker: str) -> PriceBar:
    flags = list(bar.quality_flags)
    missing = [
        name
        for name, value in (
            ("open", bar.open),
            ("high", bar.high),
            ("low", bar.low),
            ("close", bar.close),
            ("volume", bar.volume),
        )
        if value is None
    ]
    if missing:
        flags.append("missing_ohlcv")
    if bar.adj_close is None:
        flags.append("null_adj_close")
    for name, value in (("open", bar.open), ("high", bar.high), ("low", bar.low), ("close", bar.close)):
        if value is not None and value <= 0:
            flags.append("non_positive_price")
            break
    if _ohlc_inconsistent(bar):
        flags.append("ohlc_inconsistent")
    if bar.volume is not None and bar.volume < 0:
        flags.append("negative_volume")
    elif bar.volume is not None and bar.volume == 0 and bar.ticker != benchmark_ticker:
        flags.append("zero_volume")
    elif bar.volume is not None and bar.volume != bar.volume.to_integral_value():
        flags.append("impossible_volume")
    return bar.model_copy(update={"quality_flags": _unique(flags)})


def _ohlc_inconsistent(bar: PriceBar) -> bool:
    present = [value for value in (bar.open, bar.high, bar.low, bar.close) if value is not None]
    if bar.high is not None and bar.low is not None and bar.high < bar.low:
        return True
    if bar.high is not None and any(bar.high < value for value in present if value is not bar.high):
        return True
    if bar.low is not None and any(bar.low > value for value in present if value is not bar.low):
        return True
    return False


def _duplicate_issues(bars: list[PriceBar]) -> list[ValidationIssue]:
    grouped: dict[tuple[str, date], list[PriceBar]] = defaultdict(list)
    for bar in bars:
        grouped[(bar.ticker, bar.bar_date)].append(bar)
    issues: list[ValidationIssue] = []
    for (ticker, bar_date), rows in grouped.items():
        if len(rows) < 2:
            continue
        for row in rows:
            if "duplicate_ticker_date" not in row.quality_flags:
                row.quality_flags.append("duplicate_ticker_date")
            issues.append(
                ValidationIssue(
                    code="duplicate_ticker_date",
                    ticker=ticker,
                    bar_date=bar_date,
                    detail=f"{len(rows)} rows share {ticker} {bar_date.isoformat()}",
                    row_payload=_payload(row),
                )
            )
    return issues


def _timezone_issues(bars: list[PriceBar]) -> list[ValidationIssue]:
    by_ticker: dict[str, set[str | None]] = defaultdict(set)
    for bar in bars:
        by_ticker[bar.ticker].add(bar.source_timezone)
        if "inconsistent_timezone" in bar.quality_flags:
            by_ticker[bar.ticker].add("flagged")
    issues: list[ValidationIssue] = []
    seen: set[str] = set()
    for bar in bars:
        if "inconsistent_timezone" not in bar.quality_flags or bar.ticker in seen:
            continue
        seen.add(bar.ticker)
        issues.append(
            ValidationIssue(
                code="inconsistent_timezone",
                ticker=bar.ticker,
                detail=f"source_timezone={bar.source_timezone or 'naive'}",
            )
        )
    for ticker, zones in by_ticker.items():
        concrete = {zone for zone in zones if zone not in {None, "flagged"}}
        if len(concrete) > 1:
            issues.append(
                ValidationIssue(
                    code="inconsistent_timezone",
                    ticker=ticker,
                    detail=f"mixed_timezones={sorted(str(zone) for zone in concrete)}",
                )
            )
    return issues


def _coverage_issues(
    bars: list[PriceBar],
    requested_start: date,
    as_of: datetime,
    history_years: int,
) -> list[ValidationIssue]:
    as_of_date = as_of.date()
    issues: list[ValidationIssue] = []
    by_ticker: dict[str, list[PriceBar]] = defaultdict(list)
    for bar in bars:
        by_ticker[bar.ticker].append(bar)
    for ticker, rows in by_ticker.items():
        dates = [row.bar_date for row in rows]
        latest = max(dates)
        earliest = min(dates)
        if latest < as_of_date - timedelta(days=STALE_AFTER_DAYS):
            _add_flag(rows, latest, "stale_data")
            issues.append(
                ValidationIssue(
                    code="stale_data",
                    ticker=ticker,
                    bar_date=latest,
                    detail=f"latest_session={latest.isoformat()} as_of={as_of_date.isoformat()}",
                )
            )
        if history_years >= 5 and (latest - earliest).days < INSUFFICIENT_SPAN_DAYS:
            _add_flag(rows, earliest, "insufficient_history")
            issues.append(
                ValidationIssue(
                    code="insufficient_history",
                    ticker=ticker,
                    bar_date=earliest,
                    detail=(
                        f"span_days={(latest - earliest).days} "
                        f"requested_start={requested_start.isoformat()} rows={len(rows)}"
                    ),
                )
            )
        elif earliest > requested_start + timedelta(days=45):
            _add_flag(rows, earliest, "insufficient_history")
            issues.append(
                ValidationIssue(
                    code="insufficient_history",
                    ticker=ticker,
                    bar_date=earliest,
                    detail=f"first_session={earliest.isoformat()} requested_start={requested_start.isoformat()}",
                )
            )
    return issues


def _session_gap_issues(
    bars: list[PriceBar],
    benchmark_bars: list[PriceBar],
    benchmark_ticker: str,
) -> list[ValidationIssue]:
    benchmark_dates = {bar.bar_date for bar in benchmark_bars if bar.ticker == benchmark_ticker}
    if not benchmark_dates:
        benchmark_dates = {bar.bar_date for bar in benchmark_bars}
    by_ticker: dict[str, set[date]] = defaultdict(set)
    for bar in bars:
        if bar.ticker == benchmark_ticker:
            continue
        by_ticker[bar.ticker].add(bar.bar_date)
    issues: list[ValidationIssue] = []
    for ticker, dates in by_ticker.items():
        if not dates:
            continue
        window = {day for day in benchmark_dates if min(dates) <= day <= max(dates)}
        for missing in sorted(window - dates):
            issues.append(
                ValidationIssue(
                    code="missing_session",
                    ticker=ticker,
                    bar_date=missing,
                    detail=f"benchmark {benchmark_ticker} has a session this symbol does not",
                )
            )
    if by_ticker:
        common = set.intersection(*(dates for dates in by_ticker.values() if dates))
        for missing in sorted(common - benchmark_dates):
            issues.append(
                ValidationIssue(
                    code="missing_session",
                    ticker=benchmark_ticker,
                    bar_date=missing,
                    detail="every retrieved equity has this session and the benchmark does not; no bar was inserted",
                )
            )
    return issues


def _add_flag(rows: list[PriceBar], bar_date: date, code: str) -> None:
    for row in rows:
        if row.bar_date == bar_date and code not in row.quality_flags:
            row.quality_flags.append(code)


def _row_detail(code: str, bar: PriceBar) -> str:
    if code == "missing_ohlcv":
        missing = [
            name
            for name, value in (
                ("open", bar.open),
                ("high", bar.high),
                ("low", bar.low),
                ("close", bar.close),
                ("volume", bar.volume),
            )
            if value is None
        ]
        return "missing=" + ",".join(missing)
    if code == "null_adj_close":
        return "adjusted close is null; row kept and excluded from return features"
    if code == "ohlc_inconsistent":
        return f"open={bar.open} high={bar.high} low={bar.low} close={bar.close}"
    if code == "negative_volume":
        return f"volume={bar.volume}"
    if code == "zero_volume":
        return "volume=0; row kept"
    if code == "impossible_volume":
        return f"volume={bar.volume}"
    if code == "non_positive_price":
        return f"open={bar.open} high={bar.high} low={bar.low} close={bar.close}"
    return code


def _payload(bar: PriceBar) -> dict[str, str]:
    return {
        "ticker": bar.ticker,
        "bar_date": bar.bar_date.isoformat(),
        "open": _text(bar.open),
        "high": _text(bar.high),
        "low": _text(bar.low),
        "close": _text(bar.close),
        "adj_close": _text(bar.adj_close),
        "volume": _text(bar.volume),
    }


def _text(value: Decimal | None) -> str:
    return "" if value is None else format(value, "f")


def _unique(flags: list[str]) -> list[str]:
    seen: list[str] = []
    for flag in flags:
        if flag not in seen:
            seen.append(flag)
    return seen
