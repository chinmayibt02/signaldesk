"""Persistent evidence ledger in the project SQLite database."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from src.evidence.chunking import content_hash
from src.evidence.models import ClaimRecord, DocumentRecord, EvidenceRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    title TEXT,
    document_type TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    publication_date TEXT,
    retrieved_at TEXT NOT NULL,
    source_url TEXT,
    file_path TEXT,
    document_hash TEXT,
    classification_method TEXT NOT NULL,
    classification_reason TEXT NOT NULL,
    extraction_status TEXT NOT NULL,
    error TEXT
);

CREATE TABLE IF NOT EXISTS evidence (
    evidence_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_title TEXT,
    source_url TEXT,
    publication_date TEXT,
    retrieved_at TEXT NOT NULL,
    page_number INTEGER,
    section TEXT,
    text TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    reliability_metadata TEXT NOT NULL,
    UNIQUE (company_id, content_hash),
    FOREIGN KEY (document_id) REFERENCES documents(document_id)
);

CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    claim_text TEXT NOT NULL,
    company_id TEXT NOT NULL,
    claim_type TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    supporting_evidence_ids TEXT NOT NULL,
    contradicting_evidence_ids TEXT NOT NULL,
    explanation TEXT NOT NULL,
    verification_timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS claim_evidence (
    claim_id TEXT NOT NULL,
    evidence_id TEXT NOT NULL,
    relation TEXT NOT NULL,
    PRIMARY KEY (claim_id, evidence_id, relation),
    FOREIGN KEY (claim_id) REFERENCES claims(claim_id),
    FOREIGN KEY (evidence_id) REFERENCES evidence(evidence_id)
);

CREATE INDEX IF NOT EXISTS idx_evidence_company ON evidence (company_id);
CREATE INDEX IF NOT EXISTS idx_evidence_document ON evidence (document_id);
CREATE INDEX IF NOT EXISTS idx_evidence_source ON evidence (source_type);
CREATE INDEX IF NOT EXISTS idx_evidence_published ON evidence (publication_date);
"""


class EvidenceLedger:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def add_document(self, record: DocumentRecord, document_hash: str | None) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO documents (
                    document_id, company_id, title, document_type, source_kind,
                    publication_date, retrieved_at, source_url, file_path, document_hash,
                    classification_method, classification_reason, extraction_status, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.document_id,
                    record.company_id,
                    record.title,
                    record.document_type,
                    record.source_kind,
                    _date(record.publication_date),
                    record.retrieved_at.isoformat(),
                    record.source_url,
                    record.file_path,
                    document_hash,
                    record.classification_method,
                    record.classification_reason,
                    record.extraction_status,
                    record.error,
                ),
            )

    def find_document_by_hash(self, company_id: str, document_hash: str) -> DocumentRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM documents
                WHERE company_id = ? AND document_hash = ? AND extraction_status = 'ok'
                """,
                (company_id, document_hash),
            ).fetchone()
        return _document(row) if row else None

    def get_document(self, document_id: str) -> DocumentRecord | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone()
        return _document(row) if row else None

    def add_evidence(self, record: EvidenceRecord) -> tuple[str, bool]:
        """Insert evidence. A matching company and content hash returns the existing id."""
        digest = record.content_hash or content_hash(record.company_id, record.text)
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT evidence_id FROM evidence WHERE company_id = ? AND content_hash = ?",
                (record.company_id, digest),
            ).fetchone()
            if existing:
                return str(existing["evidence_id"]), True
            evidence_id = record.evidence_id or str(uuid.uuid4())
            connection.execute(
                """
                INSERT INTO evidence (
                    evidence_id, company_id, document_id, source_type, source_title,
                    source_url, publication_date, retrieved_at, page_number, section,
                    text, content_hash, reliability_metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id,
                    record.company_id,
                    record.document_id,
                    record.source_type,
                    record.source_title,
                    record.source_url,
                    _date(record.publication_date),
                    record.retrieved_at.isoformat(),
                    record.page_number,
                    record.section,
                    record.text,
                    digest,
                    json.dumps(record.reliability_metadata, sort_keys=True),
                ),
            )
        return evidence_id, False

    def get_evidence(self, evidence_id: str) -> EvidenceRecord | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM evidence WHERE evidence_id = ?", (evidence_id,)).fetchone()
        return _evidence(row) if row else None

    def find_by_company(self, company_id: str) -> list[EvidenceRecord]:
        return self._query("SELECT * FROM evidence WHERE company_id = ? ORDER BY publication_date, evidence_id", (company_id,))

    def find_by_document(self, document_id: str) -> list[EvidenceRecord]:
        return self._query("SELECT * FROM evidence WHERE document_id = ? ORDER BY page_number, evidence_id", (document_id,))

    def find_by_source_type(self, source_type: str) -> list[EvidenceRecord]:
        return self._query("SELECT * FROM evidence WHERE source_type = ? ORDER BY publication_date, evidence_id", (source_type,))

    def list_all(self) -> list[EvidenceRecord]:
        return self._query("SELECT * FROM evidence ORDER BY company_id, evidence_id", ())

    def find_by_publication_date(self, start: date | None, end: date | None) -> list[EvidenceRecord]:
        clauses = ["publication_date IS NOT NULL"]
        params: list[str] = []
        if start is not None:
            clauses.append("publication_date >= ?")
            params.append(start.isoformat())
        if end is not None:
            clauses.append("publication_date <= ?")
            params.append(end.isoformat())
        sql = f"SELECT * FROM evidence WHERE {' AND '.join(clauses)} ORDER BY publication_date, evidence_id"
        return self._query(sql, tuple(params))

    def find_duplicate_hash(self, company_id: str, digest: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT evidence_id FROM evidence WHERE company_id = ? AND content_hash = ?",
                (company_id, digest),
            ).fetchone()
        return None if row is None else str(row["evidence_id"])

    def count_evidence(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS n FROM evidence").fetchone()
        return int(row["n"])

    def evidence_ids_for_claim(self, claim_id: str) -> list[tuple[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT evidence_id, relation FROM claim_evidence WHERE claim_id = ? ORDER BY relation, evidence_id",
                (claim_id,),
            ).fetchall()
        return [(str(row["evidence_id"]), str(row["relation"])) for row in rows]

    def add_claim(self, record: ClaimRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO claims (
                    claim_id, claim_text, company_id, claim_type, verification_status,
                    supporting_evidence_ids, contradicting_evidence_ids, explanation,
                    verification_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.claim_id,
                    record.claim_text,
                    record.company_id,
                    record.claim_type,
                    record.verification_status,
                    json.dumps(record.supporting_evidence_ids),
                    json.dumps(record.contradicting_evidence_ids),
                    record.explanation,
                    record.verification_timestamp.isoformat(),
                ),
            )
            connection.executemany(
                "INSERT INTO claim_evidence (claim_id, evidence_id, relation) VALUES (?, ?, ?)",
                [(record.claim_id, evidence_id, "supports") for evidence_id in record.supporting_evidence_ids]
                + [(record.claim_id, evidence_id, "contradicts") for evidence_id in record.contradicting_evidence_ids],
            )

    def instrument_id(self, company_id: str) -> str | None:
        with self._connect() as connection:
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'instruments'"
            ).fetchone()
            if exists is None:
                return None
            row = connection.execute(
                "SELECT instrument_id FROM instruments WHERE ticker = ?",
                (company_id,),
            ).fetchone()
        return None if row is None else str(row["instrument_id"])

    def _query(self, sql: str, params: tuple[str, ...]) -> list[EvidenceRecord]:
        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [_evidence(row) for row in rows]

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _date(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def _document(row: sqlite3.Row) -> DocumentRecord:
    return DocumentRecord(
        document_id=row["document_id"],
        company_id=row["company_id"],
        title=row["title"],
        document_type=row["document_type"],
        source_kind=row["source_kind"],
        publication_date=date.fromisoformat(row["publication_date"]) if row["publication_date"] else None,
        retrieved_at=datetime.fromisoformat(row["retrieved_at"]),
        source_url=row["source_url"],
        file_path=row["file_path"],
        classification_method=row["classification_method"],
        classification_reason=row["classification_reason"],
        extraction_status=row["extraction_status"],
        error=row["error"],
    )


def _evidence(row: sqlite3.Row) -> EvidenceRecord:
    metadata = json.loads(row["reliability_metadata"] or "{}")
    return EvidenceRecord(
        evidence_id=row["evidence_id"],
        company_id=row["company_id"],
        document_id=row["document_id"],
        source_type=row["source_type"],
        source_title=row["source_title"],
        source_url=row["source_url"],
        publication_date=date.fromisoformat(row["publication_date"]) if row["publication_date"] else None,
        retrieved_at=datetime.fromisoformat(row["retrieved_at"]),
        page_number=row["page_number"],
        section=row["section"],
        text=row["text"],
        content_hash=row["content_hash"],
        reliability_metadata={str(key): str(value) for key, value in metadata.items()},
    )
