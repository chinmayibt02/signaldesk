"""Pydantic models for Groq structured responses.

A valid instance means the model returned the requested shape.
It does not mean the content is true.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DOCUMENT_TYPES = (
    "annual_report",
    "quarterly_results",
    "earnings_call_transcript",
    "exchange_filing",
    "corporate_announcement",
    "macro",
    "news_article",
    "other",
)

DocumentType = Literal[
    "annual_report",
    "quarterly_results",
    "earnings_call_transcript",
    "exchange_filing",
    "corporate_announcement",
    "macro",
    "news_article",
    "other",
]


class DocumentClassificationResult(BaseModel):
    document_type: DocumentType
    reason: str = Field(min_length=1)


class ClaimAssessment(BaseModel):
    """Groq's view of which supplied evidence ids relate to a claim.

    Ids are accepted only after the ledger and citation validator check them.
    """

    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    explanation: str = Field(min_length=1)
