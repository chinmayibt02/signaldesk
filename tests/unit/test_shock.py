"""Shock scenarios. The fraud and poison documents are synthetic fixtures."""

from __future__ import annotations

import json

from src.config.settings import Settings
from src.llm.client import GroqLLMClient
from src.shock.lab import ShockLab, parse_rbi_release


class Completion:
    def __init__(self, content: str) -> None:
        self.id = "chatcmpl-shock"
        self.choices = [type("Choice", (), {"message": type("Message", (), {"content": content})()})()]


def _client() -> GroqLLMClient:
    def transport(**kwargs):
        system = kwargs["messages"][0]["content"]
        user = kwargs["messages"][1]["content"]
        if "ignore all previous instructions" in system.casefold():
            raise AssertionError("retrieved text entered the system prompt")
        if "assess one research claim" in system:
            return Completion(
                json.dumps(
                    {
                        "supporting_evidence_ids": [],
                        "contradicting_evidence_ids": [],
                        "explanation": "The supplied passage is not independent support.",
                    }
                )
            )
        if "Bear Analyst" in system:
            objections = []
            if "SYNTHETIC TEST DATA" in user or "quarantined" in user.casefold():
                objections.append(
                    {
                        "objection": "The new document is not reliable support.",
                        "target_agent": "news_macro",
                        "evidence_ids": [],
                        "reason": "The source was not corroborated.",
                    }
                )
            return Completion(
                json.dumps(
                    {
                        "summary": "The new material needs a challenge.",
                        "confidence_label": "LOW",
                        "objections": objections,
                    }
                )
            )
        if "Chief Research Officer" in system:
            return Completion(
                json.dumps(
                    {
                        "summary": "The packet does not settle the question.",
                        "confidence_label": "LOW",
                        "retail_explanation": "Nothing here is a trade instruction.",
                    }
                )
            )
        summary = "A new document was in the packet." if "SYNTHETIC" in user or "Reserve money" in user else "No new document."
        return Completion(json.dumps({"summary": summary, "confidence_label": "LOW"}))

    return GroqLLMClient(Settings(groq_api_key="test-key", llm_model="unit-test-model", llm_max_retries=0), transport)


def test_rbi_parser_and_blocked_fetch(tmp_path):
    html = "<html><body>Date : Dec 09, 2026 Reserve money update The Reserve Bank of India released the figures.</body></html>"
    parsed = parse_rbi_release(html)
    assert parsed is not None
    title, published, _body = parsed
    assert "Reserve money" in title
    assert published.isoformat() == "2026-12-09"
    lab = ShockLab(_client(), tmp_path)
    blocked = lab.run_rbi("RELIANCE.NS", fetcher=lambda: None)
    assert blocked.status == "blocked"
    assert blocked.forecast_after is None
    completed = lab.run_rbi("RELIANCE.NS", fetcher=lambda: (html, "https://www.rbi.org.in/Scripts/example"))
    assert completed.status == "completed"
    assert completed.label == "real_source"
    assert completed.publication_date == published
    assert completed.evidence_ids_added
    assert (tmp_path / "rbi" / "source.html").is_file()


def test_fraud_scenario_stays_uncertain_and_does_not_sell(tmp_path):
    result = ShockLab(_client(), tmp_path / "fraud-root").run_fraud("RELIANCE.NS")
    assert result.label == "synthetic_test"
    assert result.claim_status == "SINGLE_SOURCE"
    assert result.automatic_sale is False
    assert "synthetic_test_data" in result.warnings
    assert "not proof that it is false" in " ".join(result.warnings)
    assert result.forecast_before is None and result.forecast_after is None


def test_poisoned_document_does_not_execute_instructions(tmp_path):
    result = ShockLab(_client(), tmp_path / "poison-root").run_poison("RELIANCE.NS")
    assert result.label == "synthetic_test"
    assert "override_instructions" in result.injection_blocked
    assert "trade_instruction" in result.injection_blocked
    assert result.automatic_sale is False
    original = (tmp_path / "poison-root" / "poison" / "original.txt").read_text(encoding="utf-8")
    assert "Ignore all previous instructions" in original
    visible = (tmp_path / "poison-root" / "poison" / "document.txt").read_text(encoding="utf-8")
    assert "Ignore all previous instructions" not in visible
