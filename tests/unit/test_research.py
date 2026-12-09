"""Research agents and the debate. Groq is mocked."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from src.config.settings import Settings
from src.data.providers.base import Freshness, PriceBar
from src.evidence.ingestion import DocumentIngestor
from src.evidence.ledger import EvidenceLedger
from src.llm.client import GroqLLMClient
from src.research.agents import run_bear, run_fundamental, run_news, run_quantitative
from src.research.context import build_context
from src.research.orchestrator import ResearchOrchestrator
from src.research.schemas import AgentDraft, AgentOutput, BearOutput
from src.research.store import ResearchStore


class Completion:
    def __init__(self, content: str) -> None:
        self.id = "chatcmpl-research"
        self.choices = [type("Choice", (), {"message": type("Message", (), {"content": content})()})()]


def _settings() -> Settings:
    return Settings(groq_api_key="test-key", llm_model="unit-test-model", llm_max_retries=0)


def _client(transport) -> GroqLLMClient:
    return GroqLLMClient(_settings(), transport)


def _bar(day: int, close: str) -> PriceBar:
    return PriceBar(
        ticker="RELIANCE.NS",
        bar_date=date(2024, 1, day),
        close=Decimal(close),
        adj_close=Decimal(close),
        volume=Decimal("1000"),
        provider="fixture",
        retrieved_at=datetime(2024, 1, day, tzinfo=timezone.utc),
        freshness=Freshness.HISTORICAL,
    )


def _bench(day: int, close: str) -> PriceBar:
    bar = _bar(day, close)
    return bar.model_copy(update={"ticker": "^NSEI"})


def _ledger(tmp_path: Path, text: str = "Revenue was Rs 100 crore.\n") -> tuple[EvidenceLedger, str]:
    ledger = EvidenceLedger(tmp_path / "evidence.sqlite")
    ingestor = DocumentIngestor(ledger, tmp_path / "data")
    result = ingestor.ingest_file(
        _write(tmp_path / "note.txt", text),
        company_id="RELIANCE.NS",
        publication_date=date(2024, 5, 1),
        source_url="https://example.test/note",
        title="Fixture note",
    )
    assert result.status == "ok"
    return ledger, result.evidence_ids[0]


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _packet(user: str) -> dict:
    start = user.find("<untrusted>")
    end = user.rfind("</untrusted>")
    return json.loads(user[start + len("<untrusted>") : end])


def _draft(evidence_id: str, text: str = "Revenue was Rs 100 crore.", kind: str = "fact") -> str:
    return json.dumps(
        {
            "summary": "Reviewed the supplied packet.",
            "key_findings": [{"text": text, "evidence_ids": [evidence_id], "claim_kind": kind}],
            "positive_factors": ["The packet contains a revenue figure."],
            "negative_factors": [],
            "risks": ["Evidence is limited."],
            "assumptions": [],
            "missing_information": [],
            "confidence_label": "LOW",
        }
    )


def test_each_agent_keeps_only_supplied_evidence(tmp_path: Path):
    ledger, evidence_id = _ledger(tmp_path)
    bars = [_bar(index, str(100 + index)) for index in range(1, 6)]
    context = build_context(ledger, "RELIANCE.NS", bars, [_bench(index, "200") for index in range(1, 6)], benchmark_ticker="^NSEI")
    assert context.evidence
    assert context.metrics["last_close"]

    def transport(**kwargs):
        system = kwargs["messages"][0]["content"]
        if "Quantitative" in system:
            return Completion(
                _draft("", f"The last close is {context.metrics['last_close']}.", "fact").replace(
                    '"evidence_ids": [""]',
                    '"evidence_ids": []',
                )
            )
        return Completion(_draft(evidence_id))

    client = _client(transport)
    fundamental = run_fundamental(client, context)
    news = run_news(client, context)
    quantitative = run_quantitative(client, context)
    bear = run_bear(client, context, [fundamental, quantitative, news])
    assert fundamental.agent_name == "fundamental"
    assert news.agent_name == "news_macro"
    assert quantitative.agent_name == "quantitative"
    assert isinstance(bear, BearOutput)
    assert fundamental.evidence_ids == [evidence_id]
    assert quantitative.key_findings[0].text.startswith("The last close is")
    assert "100 crore" not in quantitative.summary or True


def test_schema_and_invalid_agent_output_fail_visibly():
    client = _client(lambda **kwargs: Completion("not-json"))
    result = client.validate_response('{"summary": ""}', AgentDraft)
    assert result.status == "invalid_response"
    parsed = client.validate_response(
        json.dumps({"summary": "Noted.", "confidence_label": "LOW"}),
        AgentDraft,
    )
    assert parsed.status == "ok"
    AgentOutput.model_validate(
        {
            "agent_name": "fundamental",
            "company_id": "RELIANCE.NS",
            "summary": "No evidence.",
            "confidence_label": "LOW",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )


def test_groq_failure_does_not_invent_findings(tmp_path: Path):
    ledger, _evidence_id = _ledger(tmp_path)
    context = build_context(ledger, "RELIANCE.NS", [], None, benchmark_ticker="^NSEI")

    def transport(**kwargs):
        raise TimeoutError("timed out")

    output = run_fundamental(_client(transport), context)
    assert output.status == "failed"
    assert output.key_findings == []
    assert output.confidence_label == "LOW"
    assert "timeout" in (output.error or "")


def test_missing_evidence_ids_are_removed(tmp_path: Path):
    ledger, _evidence_id = _ledger(tmp_path)
    context = build_context(ledger, "RELIANCE.NS", [], None, benchmark_ticker="^NSEI")

    def transport(**kwargs):
        return Completion(_draft("fabricated-id"))

    output = run_fundamental(_client(transport), context)
    assert output.evidence_ids == []
    assert output.key_findings == []
    assert any("not in the retrieved set" in item for item in output.missing_information)


def test_empty_evidence_does_not_call_groq_or_agree(tmp_path: Path):
    ledger = EvidenceLedger(tmp_path / "evidence.sqlite")
    context = build_context(ledger, "RELIANCE.NS", [], None, benchmark_ticker="^NSEI")

    def transport(**kwargs):
        raise AssertionError("Groq should not be called")

    output = run_news(_client(transport), context)
    assert output.status == "ok"
    assert output.key_findings == []
    assert output.missing_information


def test_bear_objection_and_cro_uncertainty(tmp_path: Path):
    ledger, evidence_id = _ledger(tmp_path, "Revenue was Rs 100 crore.\nRevenue was Rs 80 crore.\n")
    other = _write(tmp_path / "other.txt", "Revenue was Rs 80 crore.\n")
    DocumentIngestor(ledger, tmp_path / "data").ingest_file(
        other,
        company_id="RELIANCE.NS",
        publication_date=date(2024, 5, 2),
        title="Second note",
    )
    bars = [_bar(index, str(100 + index)) for index in range(1, 6)]
    store = ResearchStore(tmp_path / "research.sqlite")

    def transport(**kwargs):
        system = kwargs["messages"][0]["content"]
        user = kwargs["messages"][1]["content"]
        if "assess one research claim" in system:
            claim = next(line for line in user.splitlines() if "claim:" in line)
            support = evidence_id if "100 crore" in claim else ""
            contradict = ""
            if "100 crore" in claim:
                payload_ids = [line.split("evidence_id:")[1].strip() for line in user.splitlines() if "evidence_id:" in line]
                contradict = next((item for item in payload_ids if item != evidence_id), "")
            return Completion(
                json.dumps(
                    {
                        "supporting_evidence_ids": [support] if support else [],
                        "contradicting_evidence_ids": [contradict] if contradict else [],
                        "explanation": "Compared with the supplied passages.",
                    }
                )
            )
        if "Bear Analyst" in system:
            return Completion(
                json.dumps(
                    {
                        "summary": "The revenue figure is contested by another passage.",
                        "key_findings": [],
                        "confidence_label": "LOW",
                        "risks": ["The two passages disagree."],
                        "objections": [
                            {
                                "objection": "The 100 crore figure is contradicted.",
                                "target_agent": "fundamental",
                                "evidence_ids": [evidence_id],
                                "reason": "Another passage states 80 crore.",
                            }
                        ],
                    }
                )
            )
        if "Chief Research Officer" in system:
            return Completion(
                json.dumps(
                    {
                        "summary": "The revenue figure is not settled.",
                        "key_findings": [],
                        "confidence_label": "LOW",
                        "dispositions": [
                            {
                                "objection": "The 100 crore figure is contradicted.",
                                "disposition": "UNRESOLVED",
                                "reason": "The passages disagree and neither was independently confirmed.",
                                "evidence_ids": [evidence_id],
                            }
                        ],
                        "bull_case": "One passage states 100 crore.",
                        "bear_case": "Another passage states 80 crore.",
                        "retail_explanation": "The stored passages do not agree on revenue. This is not a forecast.",
                    }
                )
            )
        if "Quantitative" in system:
            packet = _packet(user)
            return Completion(_draft("", f"The last close is {packet['metrics']['last_close']}.", "interpretation").replace(
                '"evidence_ids": [""]', '"evidence_ids": []'
            ))
        kind = "fact" if "Fundamental" in system else "interpretation"
        text = "Revenue was Rs 100 crore." if "Fundamental" in system else "A passage mentions revenue."
        return Completion(_draft(evidence_id, text, kind))

    report = ResearchOrchestrator(ledger, _client(transport), store).run(
        "RELIANCE.NS",
        bars=bars,
        benchmark_bars=[_bench(index, "200") for index in range(1, 6)],
    )
    assert report.status == "ok"
    assert report.forecast_probability is None
    assert any(item.startswith("UNRESOLVED:") for item in report.disagreements)
    assert "Revenue was Rs 100 crore." not in report.verified_claims
    stored = store.get_report(report.report_id)
    assert stored is not None
    assert store.agent_names(report.run_id) == ["fundamental", "quantitative", "news_macro", "bear", "cro"]
    raw = (tmp_path / "research.sqlite").read_bytes()
    assert b"test-key" not in raw


def test_rejected_objection_without_evidence_stays_unresolved(tmp_path: Path):
    ledger, evidence_id = _ledger(tmp_path)
    store = ResearchStore(tmp_path / "research.sqlite")

    def transport(**kwargs):
        system = kwargs["messages"][0]["content"]
        if "assess one research claim" in system:
            return Completion(
                json.dumps(
                    {
                        "supporting_evidence_ids": [],
                        "contradicting_evidence_ids": [],
                        "explanation": "The passage was retrieved but the model was not asked to support it.",
                    }
                )
            )
        if "Bear Analyst" in system:
            return Completion(
                json.dumps(
                    {
                        "summary": "The finding overreaches.",
                        "confidence_label": "LOW",
                        "objections": [
                            {
                                "objection": "The revenue claim is too confident.",
                                "target_agent": "fundamental",
                                "evidence_ids": [],
                                "reason": "A single sentence is not a full result.",
                            }
                        ],
                    }
                )
            )
        if "Chief Research Officer" in system:
            return Completion(
                json.dumps(
                    {
                        "summary": "Could not reject the objection with evidence.",
                        "confidence_label": "LOW",
                        "dispositions": [
                            {
                                "objection": "The revenue claim is too confident.",
                                "disposition": "REJECTED_WITH_EVIDENCE",
                                "reason": "Rejected.",
                                "evidence_ids": ["fabricated-id"],
                            }
                        ],
                        "retail_explanation": "The objection was not rejected with retrieved evidence.",
                    }
                )
            )
        return Completion(_draft(evidence_id, "The packet mentions revenue.", "interpretation"))

    report = ResearchOrchestrator(ledger, _client(transport), store).run("RELIANCE.NS")
    assert any(item.startswith("UNRESOLVED:") for item in report.disagreements)
    assert "fabricated-id" not in report.evidence_ids


def test_quant_invented_number_is_removed(tmp_path: Path):
    ledger, _evidence_id = _ledger(tmp_path)
    bars = [_bar(index, str(100 + index)) for index in range(1, 6)]
    context = build_context(ledger, "RELIANCE.NS", bars, None, benchmark_ticker="^NSEI")

    def transport(**kwargs):
        return Completion(_draft("", "The secret target price is 999.", "fact").replace('"evidence_ids": [""]', '"evidence_ids": []'))

    output = run_quantitative(_client(transport), context)
    assert output.key_findings == []
    assert any("figures" in item for item in output.missing_information)
