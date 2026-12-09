"""Stored paper-account state, transactions, and rejections."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from src.evidence.ledger import new_id
from src.portfolio.engine import Account, Decision, Holding, Order

SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_accounts (
    account_id TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_transactions (
    transaction_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    ticker TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    price TEXT NOT NULL,
    accepted INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_rejections (
    rejection_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    sector_check TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class PortfolioStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def save(self, account_id: str, account: Account, order: Order | None, decision: Decision) -> None:
        payload = account.model_dump(mode="json")
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO paper_accounts (account_id, state_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET state_json = excluded.state_json, updated_at = excluded.updated_at
                """,
                (account_id, json.dumps(payload), _now()),
            )
            if order is not None:
                connection.execute(
                    """
                    INSERT INTO paper_transactions (
                        transaction_id, account_id, ticker, side, quantity, price, accepted, reason, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id(),
                        account_id,
                        order.ticker,
                        order.side,
                        order.quantity,
                        format(order.price, "f"),
                        int(decision.accepted),
                        decision.reason,
                        _now(),
                    ),
                )
            if not decision.accepted:
                connection.execute(
                    """
                    INSERT INTO paper_rejections (rejection_id, account_id, reason, sector_check, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (new_id(), account_id, decision.reason, decision.sector_check, _now()),
                )

    def load(self, account_id: str) -> Account | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT state_json FROM paper_accounts WHERE account_id = ?",
                (account_id,),
            ).fetchone()
        if row is None:
            return None
        payload = json.loads(row["state_json"])
        holdings = {
            ticker: Holding.model_validate(holding)
            for ticker, holding in payload["holdings"].items()
        }
        return Account(
            cash=Decimal(str(payload["cash"])),
            holdings=holdings,
            realised_pnl=Decimal(str(payload["realised_pnl"])),
            peak_value=Decimal(str(payload["peak_value"])),
        )

    def recent_transactions(self, account_id: str, *, limit: int = 20) -> list[dict[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT ticker, side, quantity, price, accepted, reason, created_at
                FROM paper_transactions
                WHERE account_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (account_id, limit),
            ).fetchall()
        return [
            {
                "ticker": row["ticker"],
                "side": row["side"],
                "quantity": str(row["quantity"]),
                "price": row["price"],
                "accepted": "yes" if row["accepted"] else "no",
                "reason": row["reason"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def recent_rejections(self, account_id: str, *, limit: int = 20) -> list[dict[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT reason, sector_check, created_at
                FROM paper_rejections
                WHERE account_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (account_id, limit),
            ).fetchall()
        return [
            {
                "reason": row["reason"],
                "sector_check": row["sector_check"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
