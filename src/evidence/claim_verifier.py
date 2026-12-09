"""Assess a claim against retrieved evidence.

Groq may point at evidence ids. Those ids are kept only when they exist in the
retrieved set and the citation validator accepts them. A Groq failure does not
become a supported claim.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone

from src.evidence.citation_validator import CitationValidator
from src.evidence.ledger import EvidenceLedger, new_id
from src.evidence.models import ClaimRecord, EvidenceRecord
from src.evidence.retrieval import EvidenceRetriever
from src.llm.client import GroqLLMClient
from src.llm.schemas import ClaimAssessment

logger = logging.getLogger("signal_desk.evidence")

_SYSTEM = (
    "You assess one research claim against the supplied evidence passages. "
    "Use only the evidence_id values in the user message. "
    "Do not invent evidence ids, page numbers, URLs, quotations, or financial figures. "
    "A passage that only shares a company name is not support. "
    "If the passages do not establish or contradict the claim, return empty id lists. "
    "Absence of a contradiction is not support."
)


class ClaimVerifier:
    def __init__(self, ledger: EvidenceLedger, retriever: EvidenceRetriever, client: GroqLLMClient) -> None:
        self.ledger = ledger
        self.retriever = retriever
        self.client = client
        self.citations = CitationValidator(ledger)

    def verify(
        self,
        *,
        claim_text: str,
        company_id: str,
        claim_type: str,
        as_of: date | None = None,
        limit: int = 8,
    ) -> ClaimRecord:
        retrieved = self.retriever.search(
            claim_text,
            company_id=company_id,
            published_to=as_of,
            limit=limit,
        )
        passages = [item for item, _score in retrieved]
        timestamp = datetime.now(timezone.utc)
        if not passages:
            return self._store(
                claim_text,
                company_id,
                claim_type,
                "INSUFFICIENT_EVIDENCE",
                [],
                [],
                "No evidence was retrieved for this company and date window.",
                timestamp,
            )
        result = self.client.complete_structured(
            system=_SYSTEM,
            user=_user_payload(claim_text, passages),
            schema=ClaimAssessment,
        )
        if result.status != "ok" or not result.parsed:
            logger.info("claim_verification_unavailable status=%s", result.status)
            return self._store(
                claim_text,
                company_id,
                claim_type,
                "INSUFFICIENT_EVIDENCE",
                [],
                [],
                f"Verification was not completed because the language model returned {result.status}.",
                timestamp,
            )
        assessment = ClaimAssessment.model_validate(result.parsed)
        allowed = {item.evidence_id: item for item in passages}
        rejected = [
            evidence_id
            for evidence_id in assessment.supporting_evidence_ids + assessment.contradicting_evidence_ids
            if evidence_id not in allowed
        ]
        supporting, partial_ids, _topic = self._split(assessment.supporting_evidence_ids, allowed, claim_text, company_id)
        _full_contra, partial_contra, topic_contra = self._split(
            assessment.contradicting_evidence_ids,
            allowed,
            claim_text,
            company_id,
        )
        contradicting = [item for item in partial_contra + topic_contra if item not in supporting]
        status = _status(supporting, partial_ids, contradicting, assessment_had_ids=bool(
            assessment.supporting_evidence_ids or assessment.contradicting_evidence_ids
        ))
        notes = [assessment.explanation]
        if rejected:
            notes.append("Rejected evidence ids that were not in the retrieved set: " + ", ".join(rejected))
        if partial_ids and not supporting:
            notes.append("Some citations matched only part of the claimed figures.")
        return self._store(
            claim_text,
            company_id,
            claim_type,
            status,
            supporting or partial_ids,
            contradicting,
            " ".join(notes),
            timestamp,
        )

    def _split(
        self,
        evidence_ids: list[str],
        allowed: dict[str, EvidenceRecord],
        claim_text: str,
        company_id: str,
    ) -> tuple[list[str], list[str], list[str]]:
        full: list[str] = []
        partial: list[str] = []
        topic: list[str] = []
        for evidence_id in evidence_ids:
            record = allowed.get(evidence_id)
            if record is None:
                continue
            check = self.citations.validate(
                evidence_id=evidence_id,
                company_id=company_id,
                claim_text=claim_text,
                document_id=record.document_id,
            )
            if check.supports_claim:
                full.append(evidence_id)
            elif check.support_level == "partial":
                partial.append(evidence_id)
            elif check.topic_match:
                topic.append(evidence_id)
        return full, partial, topic

    def _store(
        self,
        claim_text: str,
        company_id: str,
        claim_type: str,
        status: str,
        supporting: list[str],
        contradicting: list[str],
        explanation: str,
        timestamp: datetime,
    ) -> ClaimRecord:
        record = ClaimRecord(
            claim_id=new_id(),
            claim_text=claim_text,
            company_id=company_id,
            claim_type=claim_type,
            verification_status=status,  # type: ignore[arg-type]
            supporting_evidence_ids=supporting,
            contradicting_evidence_ids=contradicting,
            explanation=explanation,
            verification_timestamp=timestamp,
        )
        self.ledger.add_claim(record)
        return record


def _status(supporting: list[str], partial: list[str], contradicting: list[str], *, assessment_had_ids: bool) -> str:
    if supporting and contradicting:
        return "PARTIALLY_SUPPORTED"
    if supporting:
        return "SUPPORTED"
    if partial and not contradicting:
        return "PARTIALLY_SUPPORTED"
    if contradicting:
        return "CONTRADICTED"
    if assessment_had_ids:
        return "INSUFFICIENT_EVIDENCE"
    return "UNSUPPORTED"


def _user_payload(claim_text: str, passages: list[EvidenceRecord]) -> str:
    lines = [f"claim: {claim_text}", "evidence:"]
    for item in passages:
        lines.append(
            "\n".join(
                [
                    f"evidence_id: {item.evidence_id}",
                    f"document_id: {item.document_id}",
                    f"page_number: {item.page_number if item.page_number is not None else ''}",
                    f"section: {item.section or ''}",
                    f"text: {item.text}",
                ]
            )
        )
    return "\n\n".join(lines)
