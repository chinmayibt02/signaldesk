"""Check that a citation points at a real passage and is more than a name-drop.

Hard rule: every numeric token in the claim must appear in the cited span.
"""

from __future__ import annotations

import re

from src.evidence.chunking import normalize_text
from src.evidence.ledger import EvidenceLedger
from src.evidence.models import CitationCheck

_STOPWORDS = {
    "the",
    "and",
    "for",
    "was",
    "were",
    "with",
    "from",
    "that",
    "this",
    "its",
    "are",
    "has",
    "had",
    "have",
    "not",
    "but",
    "per",
    "rs",
    "inr",
    "crore",
    "lakh",
    "company",
    "limited",
    "ltd",
}


class CitationValidator:
    def __init__(self, ledger: EvidenceLedger) -> None:
        self.ledger = ledger

    def validate(
        self,
        *,
        evidence_id: str,
        company_id: str,
        claim_text: str,
        document_id: str | None = None,
        quote: str | None = None,
        page_number: int | None = None,
        section: str | None = None,
    ) -> CitationCheck:
        record = self.ledger.get_evidence(evidence_id)
        reasons: list[str] = []
        if record is None:
            return CitationCheck(
                evidence_id=evidence_id,
                exists=False,
                company_match=False,
                document_match=False,
                quote_found=False,
                page_valid=False,
                section_valid=False,
                support_level="none",
                topic_match=False,
                supports_claim=False,
                numbers_all_found=False,
                missing_numbers=extract_numbers(claim_text),
                reasons=["evidence_id_not_in_ledger"],
            )
        company_match = record.company_id == company_id
        if not company_match:
            reasons.append("company_mismatch")
        document_match = document_id is None or record.document_id == document_id
        if not document_match:
            reasons.append("document_mismatch")
        quote_found = True
        if quote and normalize_text(quote).casefold() not in normalize_text(record.text).casefold():
            quote_found = False
            reasons.append("quote_not_in_passage")
        page_valid = page_number is None or record.page_number == page_number
        if not page_valid:
            reasons.append("page_mismatch")
        section_valid = section is None or (record.section or "") == section
        if not section_valid:
            reasons.append("section_mismatch")
        numbers_ok, missing_numbers = numbers_in_span(claim_text, record.text)
        if not numbers_ok:
            reasons.append("claim_numbers_missing_from_passage")
        support_level, topic_match = _overlap(claim_text, record.text, company_id)
        if not topic_match:
            reasons.append("no_substantive_overlap")
        metadata_ok = company_match and document_match and quote_found and page_valid and section_valid
        # Full support requires every claim number in the span. Partial keeps some overlap.
        if not metadata_ok:
            support_level = "none"
            topic_match = False
        elif support_level == "full" and not numbers_ok:
            support_level = "partial" if topic_match else "none"
        supports = metadata_ok and numbers_ok and support_level == "full"
        return CitationCheck(
            evidence_id=evidence_id,
            exists=True,
            company_match=company_match,
            document_match=document_match,
            quote_found=quote_found,
            page_valid=page_valid,
            section_valid=section_valid,
            support_level=support_level,
            topic_match=metadata_ok and topic_match,
            supports_claim=supports,
            numbers_all_found=numbers_ok,
            missing_numbers=missing_numbers,
            reasons=reasons,
        )


def numbers_in_span(claim_text: str, passage: str) -> tuple[bool, list[str]]:
    """Every numeric token in the claim must appear in the passage."""
    claim_numbers = extract_numbers(claim_text)
    if not claim_numbers:
        return True, []
    passage_numbers = set(extract_numbers(passage))
    missing = [number for number in claim_numbers if number not in passage_numbers]
    return not missing, missing


def extract_numbers(text: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", text)


def _overlap(claim_text: str, passage: str, company_id: str) -> tuple[str, bool]:
    claim_numbers = extract_numbers(claim_text)
    passage_numbers = set(extract_numbers(passage))
    word_overlap = _content_words(claim_text, company_id) & _content_words(passage, company_id)
    matched = [number for number in claim_numbers if number in passage_numbers]
    topic_match = bool(word_overlap) or bool(matched)
    if claim_numbers:
        if not matched or not word_overlap:
            return "none", topic_match
        if len(matched) == len(claim_numbers):
            return "full", True
        return "partial", True
    if len(word_overlap) >= 2:
        return "full", True
    return "none", topic_match


def _content_words(text: str, company_id: str) -> set[str]:
    company = set(re.findall(r"[a-z0-9]+", company_id.casefold()))
    words = set(re.findall(r"[a-z]{3,}", text.casefold()))
    return words - _STOPWORDS - company
