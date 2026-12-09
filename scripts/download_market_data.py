"""Download, validate, and store historical NSE market data.

Documented command, from the repository root:

    python scripts/download_market_data.py

The watchlist, benchmark, and five-year window come from settings
(environment variables or the defaults in src/config/settings.py).
Upstox credentials are optional. When they are blank, this command
stays on Yahoo Finance historical bars.

Examples:

    python scripts/download_market_data.py --years 5
    python scripts/download_market_data.py --tickers RELIANCE.NS,TCS.NS --start 2021-01-01 --end 2026-12-09
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import load_settings
from src.data.ingestion.market_ingestion import MarketIngestion
from src.data.providers.upstox import UpstoxProvider
from src.data.providers.yahoo_finance import YahooFinanceProvider
from src.data.storage.market_storage import MarketStorage


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download, validate, and store historical market data.")
    parser.add_argument("--tickers", help="Comma-separated Yahoo tickers. Defaults to the configured watchlist.")
    parser.add_argument("--benchmark", help="Benchmark Yahoo ticker. Defaults to the configured benchmark.")
    parser.add_argument("--years", type=int, help="History length in years, counted back from today or --end.")
    parser.add_argument("--start", help="Inclusive start date YYYY-MM-DD.")
    parser.add_argument("--end", help="Inclusive end date YYYY-MM-DD.")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    settings = load_settings(ROOT)
    storage = MarketStorage(settings.signal_desk_data_dir, settings.signal_desk_db_path)
    provider = YahooFinanceProvider(storage.raw_dir, settings.signal_desk_timezone)
    upstox = UpstoxProvider(
        access_token=settings.upstox_token(),
        api_key=settings.upstox_api_key,
        api_secret=settings.upstox_api_secret,
        redirect_uri=settings.upstox_redirect_uri,
    )
    upstox_status = upstox.status()

    tickers = (
        [part.strip() for part in args.tickers.split(",") if part.strip()]
        if args.tickers
        else settings.universe()
    )
    benchmark = args.benchmark or settings.signal_desk_benchmark
    if args.start or args.end:
        start = date.fromisoformat(args.start) if args.start else settings.history_window()[0]
        end = date.fromisoformat(args.end) if args.end else settings.history_window()[1]
    elif args.years:
        end = date.today()
        start = end - timedelta(days=365 * args.years)
    else:
        start, end = settings.history_window()

    history_years = args.years if args.years else settings.signal_desk_history_years
    if args.start or args.end:
        history_years = max(0, (end - start).days // 365)

    ingestion = MarketIngestion(
        provider,
        storage,
        timezone_name=settings.signal_desk_timezone,
        history_years=history_years,
        pause_seconds=0.4,
    )
    summary = ingestion.run(tickers, benchmark, start, end)

    print(f"run_id={summary.run_id}")
    print(f"requested_window={start.isoformat()}..{end.isoformat()}")
    print(
        f"benchmark={summary.benchmark.ticker} status={summary.benchmark.status} "
        f"rows={summary.benchmark.rows} "
        f"range={_span(summary.benchmark.date_min, summary.benchmark.date_max)} "
        f"error={summary.benchmark.error or ''}"
    )
    print(f"tickers_requested={len(summary.tickers)}")
    print(f"tickers_succeeded={len([item for item in summary.tickers if item.status == 'ok'])}")
    print(f"tickers_failed={len([item for item in summary.tickers if item.status != 'ok'])}")
    for item in summary.tickers:
        print(
            f"ticker={item.ticker} status={item.status} rows={item.rows} "
            f"range={_span(item.date_min, item.date_max)} error={item.error or ''}"
        )
    print(f"records_stored={summary.rows_stored}")
    print(f"stored_range={_span(summary.date_min, summary.date_max)}")
    print(f"features_rows={summary.features_rows}")
    print(f"validation_issues={summary.validation_issue_counts}")
    print(f"upstox={upstox_status.freshness.value}:{upstox_status.detail}")
    for limitation in summary.limitations:
        print(f"limitation={limitation}")
    print(f"catalogue={summary.catalogue_path}")
    print(f"features={summary.features_path or ''}")
    return 0 if summary.benchmark.status == "ok" or any(item.status == "ok" for item in summary.tickers) else 1


def _span(start: date | None, end: date | None) -> str:
    if start is None or end is None:
        return "none"
    return f"{start.isoformat()}..{end.isoformat()}"


if __name__ == "__main__":
    raise SystemExit(main())
