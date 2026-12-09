"""Shared agent output. Confidence labels are qualitative, not probabilities."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ConfidenceLabel = Literal["LOW", "MODERATE", "HIGH"]
Disposition = Literal["ACCEPTED", "PARTIALLY_ACCEPTED", "REJECTED_WITH_EVIDENCE", "UNRESOLVED"]


class KeyFinding(BaseModel):
    text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    claim_kind: Literal["fact", "interpretation", "assumption"] = "interpretation"


class AgentOutput(BaseModel):
    agent_name: str
    company_id: str
    summary: str
    key_findings: list[KeyFinding] = Field(default_factory=list)
    positive_factors: list[str] = Field(default_factory=list)
    negative_factors: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    confidence_label: ConfidenceLabel
    timestamp: datetime
    status: Literal["ok", "failed"] = "ok"
    error: str | None = None


class AgentDraft(BaseModel):
    """Shape requested from Groq. Identity fields are set by the application."""

    summary: str = Field(min_length=1)
    key_findings: list[KeyFinding] = Field(default_factory=list)
    positive_factors: list[str] = Field(default_factory=list)
    negative_factors: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    confidence_label: ConfidenceLabel = "LOW"


class Objection(BaseModel):
    objection: str = Field(min_length=1)
    target_agent: str
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str = Field(min_length=1)


class BearDraft(AgentDraft):
    objections: list[Objection] = Field(default_factory=list)


class BearOutput(AgentOutput):
    objections: list[Objection] = Field(default_factory=list)


class ObjectionDisposition(BaseModel):
    objection: str
    disposition: Disposition
    reason: str
    evidence_ids: list[str] = Field(default_factory=list)


class CroDraft(AgentDraft):
    dispositions: list[ObjectionDisposition] = Field(default_factory=list)
    bull_case: str = ""
    bear_case: str = ""
    retail_explanation: str = ""


class ResearchReport(BaseModel):
    report_id: str
    run_id: str
    company_id: str
    company_overview: str
    fundamental_analysis: str
    quantitative_analysis: str
    news_macro_analysis: str
    bull_case: str
    bear_case: str
    disagreements: list[str] = Field(default_factory=list)
    verified_claims: list[str] = Field(default_factory=list)
    unverified_claims: list[str] = Field(default_factory=list)
    main_risks: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    cro_synthesis: str
    evidence_ids: list[str] = Field(default_factory=list)
    data_freshness: str
    model: str | None = None
    created_at: datetime
    status: Literal["ok", "failed"] = "ok"
    forecast_probability: str | None = None
