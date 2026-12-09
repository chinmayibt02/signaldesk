"""Audit trail for a research run. API keys are not written."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from src.evidence.ledger import new_id
from src.research.schemas import AgentOutput, ObjectionDisposition, ResearchReport

SCHEMA = """
CREATE TABLE IF NOT EXISTS research_runs (
    run_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    model TEXT,
    status TEXT NOT NULL,
    retrieved_evidence_ids TEXT NOT NULL,
    error TEXT
);
CREATE TABLE IF NOT EXISTS agent_outputs (
    output_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    status TEXT NOT NULL,
    model TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    input_json TEXT NOT NULL,
    output_json TEXT NOT NULL,
    error TEXT
);
CREATE TABLE IF NOT EXISTS debate_outcomes (
    outcome_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    objection TEXT NOT NULL,
    disposition TEXT NOT NULL,
    reason TEXT NOT NULL,
    evidence_ids TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_reports (
    report_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    company_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    model TEXT,
    report_json TEXT NOT NULL,
    validation_json TEXT NOT NULL
);
"""


class ResearchStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def start_run(self, company_id: str, evidence_ids: list[str], model: str | None) -> str:
        run_id = new_id()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO research_runs (
                    run_id, company_id, started_at, model, status, retrieved_evidence_ids
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, company_id, _now(), model, "running", json.dumps(evidence_ids)),
            )
        return run_id

    def save_agent(
        self,
        run_id: str,
        output: AgentOutput,
        *,
        model: str | None,
        input_payload: str,
        started_at: datetime,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO agent_outputs (
                    output_id, run_id, agent_name, status, model, started_at, finished_at,
                    input_json, output_json, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    run_id,
                    output.agent_name,
                    output.status,
                    model,
                    started_at.isoformat(),
                    output.timestamp.isoformat(),
                    input_payload,
                    output.model_dump_json(),
                    output.error,
                ),
            )

    def save_dispositions(self, run_id: str, dispositions: list[ObjectionDisposition]) -> None:
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO debate_outcomes (
                    outcome_id, run_id, objection, disposition, reason, evidence_ids
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (new_id(), run_id, item.objection, item.disposition, item.reason, json.dumps(item.evidence_ids))
                    for item in dispositions
                ],
            )

    def save_report(self, report: ResearchReport, validation: list[dict]) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO research_reports (
                    report_id, run_id, company_id, created_at, model, report_json, validation_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.report_id,
                    report.run_id,
                    report.company_id,
                    report.created_at.isoformat(),
                    report.model,
                    report.model_dump_json(),
                    json.dumps(validation),
                ),
            )
            connection.execute(
                "UPDATE research_runs SET finished_at = ?, status = ? WHERE run_id = ?",
                (report.created_at.isoformat(), report.status, report.run_id),
            )

    def get_report(self, report_id: str) -> ResearchReport | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT report_json FROM research_reports WHERE report_id = ?",
                (report_id,),
            ).fetchone()
        if row is None:
            return None
        return ResearchReport.model_validate_json(row["report_json"])

    def agent_names(self, run_id: str) -> list[str]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT agent_name FROM agent_outputs WHERE run_id = ? ORDER BY started_at",
                (run_id,),
            ).fetchall()
        return [str(row["agent_name"]) for row in rows]

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
