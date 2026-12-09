"""Persist raw provider files, flagged bars, and the data catalogue."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from src.data.ingestion.normalize import decimal_to_text
from src.data.providers.base import PriceBar
from src.data.validation.market_validation import ValidationReport

SCHEMA = """
CREATE TABLE IF NOT EXISTS instruments (
    instrument_id TEXT PRIMARY KEY,
    ticker TEXT UNIQUE NOT NULL,
    name TEXT,
    exchange TEXT,
    currency TEXT,
    sector TEXT,
    sector_source TEXT,
    is_benchmark INTEGER NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS price_bars (
    bar_id TEXT PRIMARY KEY,
    instrument_id TEXT NOT NULL,
    ticker TEXT NOT NULL,
    bar_date TEXT NOT NULL,
    interval TEXT NOT NULL,
    open TEXT,
    high TEXT,
    low TEXT,
    close TEXT,
    adj_close TEXT,
    volume TEXT,
    provider TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    freshness TEXT NOT NULL,
    adjustment_method TEXT,
    source_timezone TEXT,
    quality_flags TEXT NOT NULL,
    raw_path TEXT,
    FOREIGN KEY (instrument_id) REFERENCES instruments(instrument_id)
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    tickers_requested TEXT NOT NULL,
    rows_written INTEGER NOT NULL,
    error TEXT
);

CREATE TABLE IF NOT EXISTS data_quality_issues (
    issue_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    ticker TEXT,
    bar_date TEXT,
    code TEXT NOT NULL,
    detail TEXT NOT NULL,
    row_payload TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_price_bars_ticker_date ON price_bars (ticker, bar_date);
"""


def safe_ticker(ticker: str) -> str:
    return (
        ticker.replace("^", "INDEX_")
        .replace("|", "_")
        .replace("/", "_")
        .replace("\\", "_")
        .replace(":", "_")
    )


def stamp_for_filename(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


class MarketStorage:
    def __init__(self, data_dir: Path, db_path: Path) -> None:
        self.data_dir = data_dir
        self.db_path = db_path
        self.raw_dir = data_dir / "raw" / "market"
        self.processed_dir = data_dir / "processed" / "market"
        self.feature_dir = data_dir / "processed" / "features"
        self.metadata_dir = data_dir / "metadata"

    def ensure_layout(self) -> None:
        for path in (
            self.raw_dir,
            self.processed_dir,
            self.feature_dir,
            self.metadata_dir,
            self.db_path.parent,
        ):
            path.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def replace_bars(
        self,
        bars: list[PriceBar],
        *,
        tickers: list[str],
        benchmark_ticker: str,
        run_id: str,
        provider: str,
        started_at: datetime,
        status: str,
        error: str | None,
        report: ValidationReport,
    ) -> int:
        """Replace the stored window for these tickers with this retrieval.

        Raw timestamped files from older runs stay on disk. Inside this set,
        duplicate and invalid rows are inserted, not dropped.
        """
        self.ensure_layout()
        finished_at = datetime.now(timezone.utc)
        with self._connect() as connection:
            for ticker in tickers:
                connection.execute(
                    "DELETE FROM price_bars WHERE ticker = ? AND provider = ? AND interval = '1d'",
                    (ticker, provider),
                )
                connection.execute(
                    """
                    INSERT INTO instruments (
                        instrument_id, ticker, name, exchange, currency, sector,
                        sector_source, is_benchmark, active
                    ) VALUES (?, ?, NULL, NULL, NULL, NULL, NULL, ?, 1)
                    ON CONFLICT(ticker) DO UPDATE SET is_benchmark = excluded.is_benchmark
                    """,
                    (str(uuid.uuid4()), ticker, 1 if ticker == benchmark_ticker else 0),
                )
            instrument_ids = {
                row["ticker"]: row["instrument_id"]
                for row in connection.execute("SELECT ticker, instrument_id FROM instruments")
            }
            connection.executemany(
                """
                INSERT INTO price_bars (
                    bar_id, instrument_id, ticker, bar_date, interval, open, high, low,
                    close, adj_close, volume, provider, retrieved_at, freshness,
                    adjustment_method, source_timezone, quality_flags, raw_path
                ) VALUES (?, ?, ?, ?, '1d', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        str(uuid.uuid4()),
                        instrument_ids[bar.ticker],
                        bar.ticker,
                        bar.bar_date.isoformat(),
                        decimal_to_text(bar.open),
                        decimal_to_text(bar.high),
                        decimal_to_text(bar.low),
                        decimal_to_text(bar.close),
                        decimal_to_text(bar.adj_close),
                        decimal_to_text(bar.volume),
                        bar.provider,
                        bar.retrieved_at.isoformat(),
                        bar.freshness.value,
                        bar.adjustment_method,
                        bar.source_timezone,
                        "|".join(bar.quality_flags),
                        bar.raw_path,
                    )
                    for bar in bars
                ],
            )
            connection.execute(
                """
                INSERT INTO ingestion_runs (
                    run_id, provider, started_at, finished_at, status,
                    tickers_requested, rows_written, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    provider,
                    started_at.isoformat(),
                    finished_at.isoformat(),
                    status,
                    json.dumps(tickers),
                    len(bars),
                    error,
                ),
            )
            connection.executemany(
                """
                INSERT INTO data_quality_issues (
                    issue_id, run_id, ticker, bar_date, code, detail, row_payload, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        str(uuid.uuid4()),
                        run_id,
                        issue.ticker,
                        issue.bar_date.isoformat() if issue.bar_date else None,
                        issue.code,
                        issue.detail,
                        json.dumps(issue.row_payload) if issue.row_payload else None,
                        finished_at.isoformat(),
                    )
                    for issue in report.issues
                ],
            )
        self.write_processed_csv(bars)
        return len(bars)

    def write_processed_csv(self, bars: list[PriceBar]) -> Path:
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        path = self.processed_dir / "daily_bars.csv"
        _write_bars(path, bars)
        by_ticker: dict[str, list[PriceBar]] = {}
        for bar in bars:
            by_ticker.setdefault(bar.ticker, []).append(bar)
        ticker_dir = self.processed_dir / "by_ticker"
        ticker_dir.mkdir(parents=True, exist_ok=True)
        for ticker, rows in by_ticker.items():
            _write_bars(ticker_dir / f"{safe_ticker(ticker)}.csv", rows)
        return path

    def write_feature_table(self, rows: list[dict[str, str]], meta: dict) -> Path | None:
        if not rows and not meta:
            return None
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        path = self.feature_dir / "market_features.csv"
        if rows:
            import csv

            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        else:
            path.write_text("", encoding="utf-8")
        (self.feature_dir / "market_features.meta.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return path

    def write_validation_report(self, report: ValidationReport) -> Path:
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        path = self.metadata_dir / "market_validation_report.json"
        path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return path

    def write_catalogue(self, catalogue: dict) -> Path:
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        path = self.metadata_dir / "data_catalogue.json"
        path.write_text(json.dumps(catalogue, indent=2, sort_keys=True), encoding="utf-8")
        return path

    def load_bars(self, ticker: str | None = None) -> list[PriceBar]:
        query = "SELECT * FROM price_bars"
        params: tuple[str, ...] = ()
        if ticker is not None:
            query += " WHERE ticker = ?"
            params = (ticker,)
        query += " ORDER BY ticker, bar_date, bar_id"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        loaded: list[PriceBar] = []
        for row in rows:
            loaded.append(
                PriceBar(
                    ticker=row["ticker"],
                    bar_date=date.fromisoformat(row["bar_date"]),
                    open=_decimal(row["open"]),
                    high=_decimal(row["high"]),
                    low=_decimal(row["low"]),
                    close=_decimal(row["close"]),
                    adj_close=_decimal(row["adj_close"]),
                    volume=_decimal(row["volume"]),
                    provider=row["provider"],
                    retrieved_at=datetime.fromisoformat(row["retrieved_at"]),
                    freshness=row["freshness"],
                    adjustment_method=row["adjustment_method"],
                    source_timezone=row["source_timezone"],
                    quality_flags=[flag for flag in (row["quality_flags"] or "").split("|") if flag],
                    raw_path=row["raw_path"],
                )
            )
        return loaded

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection


def _write_bars(path: Path, bars: list[PriceBar]) -> None:
    import csv

    fields = [
        "ticker",
        "bar_date",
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
        "raw_path",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for bar in bars:
            writer.writerow(
                {
                    "ticker": bar.ticker,
                    "bar_date": bar.bar_date.isoformat(),
                    "open": decimal_to_text(bar.open) or "",
                    "high": decimal_to_text(bar.high) or "",
                    "low": decimal_to_text(bar.low) or "",
                    "close": decimal_to_text(bar.close) or "",
                    "adj_close": decimal_to_text(bar.adj_close) or "",
                    "volume": decimal_to_text(bar.volume) or "",
                    "provider": bar.provider,
                    "retrieved_at": bar.retrieved_at.isoformat(),
                    "freshness": bar.freshness.value,
                    "adjustment_method": bar.adjustment_method or "",
                    "source_timezone": bar.source_timezone or "",
                    "quality_flags": "|".join(bar.quality_flags),
                    "raw_path": bar.raw_path or "",
                }
            )


def _decimal(value: str | None) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(value)
