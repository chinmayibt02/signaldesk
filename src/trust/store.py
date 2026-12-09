"""Persist trust decisions. Original text is kept."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from src.evidence.ledger import new_id
from src.trust.corroboration import Corroboration
from src.trust.injection import InjectionScan
from src.trust.rumour import RumourAssessment
from src.trust.sources import SourceRecord, describe_source

SCHEMA = """
CREATE TABLE IF NOT EXISTS trust_events (
    event_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
"""


class TrustStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def save_source(self, record: SourceRecord) -> None:
        self._save("source", describe_source(record) | {"text": record.text})

    def save_corroboration(self, claim_text: str, result: Corroboration) -> None:
        self._save("corroboration", {"claim_text": claim_text, **result.model_dump()})

    def save_rumour(self, result: RumourAssessment) -> None:
        self._save("rumour", result.model_dump())

    def save_injection(self, scan: InjectionScan) -> None:
        self._save("injection", scan.model_dump())

    def counts(self) -> dict[str, int]:
        with self._connect() as connection:
            rows = connection.execute("SELECT kind, COUNT(*) AS n FROM trust_events GROUP BY kind").fetchall()
        return {str(row["kind"]): int(row["n"]) for row in rows}

    def _save(self, kind: str, payload: dict) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO trust_events (event_id, kind, payload_json) VALUES (?, ?, ?)",
                (new_id(), kind, json.dumps(payload, default=str)),
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection
