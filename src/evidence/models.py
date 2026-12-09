"""Records shared by ingestion, the ledger, and verification."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

VerificationStatus = Literal[
    "SUPPORTED",
    "PARTIALLY_SUPPORTED",
    "UNSUPPORTED",
    "CONTRADICTED",
    "INSUFFICIENT_EVIDENCE",
]


class PageText(BaseModel):
    page_number: int | None
    text: str


class TextChunk(BaseModel):
    page_number: int | None
    section: str | None
    text: str
    chunk_index: int


class EvidenceRecord(BaseModel):
    evidence_id: str
    company_id: str
    document_id: str
    source_type: str
    source_title: str | None
    source_url: str | None
    publication_date: date | None
    retrieved_at: datetime
    page_number: int | None
    section: str | None
    text: str
    content_hash: str
    reliability_metadata: dict[str, str] = Field(default_factory=dict)


class DocumentRecord(BaseModel):
    document_id: str
    company_id: str
    title: str | None
    document_type: str
    source_kind: str
    publication_date: date | None
    retrieved_at: datetime
    source_url: str | None
    file_path: str | None
    classification_method: str
    classification_reason: str
    extraction_status: Literal["ok", "failed"]
    error: str | None = None


class IngestResult(BaseModel):
    status: Literal["ok", "failed"]
    document_id: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    document_type: str | None = None
    error: str | None = None
    duplicate: bool = False


class CitationCheck(BaseModel):
    evidence_id: str
    exists: bool
    company_match: bool
    document_match: bool
    quote_found: bool
    page_valid: bool
    section_valid: bool
    support_level: Literal["full", "partial", "none"]
    topic_match: bool
    supports_claim: bool
    numbers_all_found: bool = True
    missing_numbers: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class ClaimRecord(BaseModel):
    claim_id: str
    claim_text: str
    company_id: str
    claim_type: str
    verification_status: VerificationStatus
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    explanation: str
    verification_timestamp: datetime
