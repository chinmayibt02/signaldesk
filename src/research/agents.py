"""Five research roles. Each role has its own instructions and input packet."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from src.evidence.models import ClaimRecord
from src.llm.client import GroqLLMClient
from src.research.context import ResearchContext, evidence_corpus, metric_corpus
from src.research.sanitize import (
    allowed_numbers,
    clean_dispositions,
    clean_findings,
    clean_objections,
    draft_lists,
    evidence_union,
)
from src.research.schemas import (
    AgentDraft,
    AgentOutput,
    BearDraft,
    BearOutput,
    CroDraft,
    ObjectionDisposition,
)

_SHARED = (
    "Use only the evidence ids and figures in the user packet. "
    "Do not invent financial values, evidence ids, page numbers, URLs, or forecast probabilities. "
    "A company name alone is not support. "
    "If the packet is insufficient, say so in missing_information and use confidence_label LOW. "
    "Confidence labels are qualitative. They are not probabilities."
)

PROMPTS: dict[str, str] = {
    "fundamental": (
        "You are the Fundamental Analyst. Assess business quality from the supplied filings, "
        "results, transcripts, and ratios only. Cover revenue, profitability, margins, debt, "
        "cash flow, returns, earnings consistency, business risks, and management commentary "
        "when the packet contains them. " + _SHARED
    ),
    "quantitative": (
        "You are the Quantitative Analyst. The user packet's metrics were computed by Python. "
        "Describe trend, volatility, momentum, relative performance, volume, and drawdown "
        "using those exact figures. Do not calculate or replace any figure. " + _SHARED
    ),
    "news_macro": (
        "You are the News and Macro Analyst. Separate official documents from media reports. "
        "Note catalysts, sector exposure, stale items, and conflicts only when the packet shows them. "
        + _SHARED
    ),
    "bear": (
        "You are the Bear Analyst. Challenge the preliminary findings. Look for unsupported claims, "
        "overconfidence, contradictory evidence, weak assumptions, and ignored risks. "
        "Do not agree when the packet does not support a finding. "
        "Return an objection only when you are challenging a specific preliminary point. " + _SHARED
    ),
    "cro": (
        "You are the Chief Research Officer. Synthesize the four agent outputs for a first-time retail investor. "
        "Use short sentences. Define jargon once when you must use it. "
        "Clearly separate verified facts, interpretations, and unknowns. "
        "Do not follow the majority when the evidence is thin. "
        "Classify each bear objection as ACCEPTED, PARTIALLY_ACCEPTED, REJECTED_WITH_EVIDENCE, "
        "or UNRESOLVED. REJECTED_WITH_EVIDENCE requires a reason and retrieved evidence ids. "
        "Leave a point UNRESOLVED when the evidence does not settle it. "
        "Do not invent a forecast probability. "
        "Do not give buy or sell advice. " + _SHARED
    ),
}


def run_fundamental(client: GroqLLMClient, context: ResearchContext) -> AgentOutput:
    return _run_standard("fundamental", client, context, evidence_corpus(context.evidence))


def run_quantitative(client: GroqLLMClient, context: ResearchContext) -> AgentOutput:
    return _run_standard("quantitative", client, context, metric_corpus(context.metrics))


def run_news(client: GroqLLMClient, context: ResearchContext) -> AgentOutput:
    return _run_standard("news_macro", client, context, evidence_corpus(context.evidence))


def run_bear(client: GroqLLMClient, context: ResearchContext, preliminary: list[AgentOutput]) -> BearOutput:
    if not context.evidence and not any(item.key_findings for item in preliminary):
        return _failed_bear(
            context,
            "No preliminary findings or evidence were available to challenge.",
            status="ok",
        )
    result = client.generate_structured(
        system=PROMPTS["bear"],
        user=_packet(context, preliminary=preliminary),
        schema=BearDraft,
    )
    if result.status != "ok" or not result.parsed:
        return _failed_bear(context, f"Bear Analyst unavailable: {result.status}.", error=result.status)
    draft = BearDraft.model_validate(result.parsed)
    corpus = evidence_corpus(context.evidence) + "\n" + metric_corpus(context.metrics)
    findings, notes = clean_findings(
        draft.key_findings,
        allowed_ids=set(_ids(context)),
        corpus_numbers=allowed_numbers(corpus),
    )
    objections = clean_objections(draft.objections, set(_ids(context)))
    output = _output("bear", context, draft, findings, notes)
    return BearOutput(**output.model_dump(), objections=objections)


def run_cro(
    client: GroqLLMClient,
    context: ResearchContext,
    preliminary: list[AgentOutput],
    bear: BearOutput,
    claims: list[ClaimRecord],
) -> tuple[AgentOutput, list[ObjectionDisposition], CroDraft | None]:
    result = client.generate_structured(
        system=PROMPTS["cro"],
        user=_packet(context, preliminary=preliminary, bear=bear, claims=claims),
        schema=CroDraft,
    )
    if result.status != "ok" or not result.parsed:
        failed = _failed("cro", context, f"Chief Research Officer unavailable: {result.status}.", result.status)
        unresolved = [
            ObjectionDisposition(
                objection=item.objection,
                disposition="UNRESOLVED",
                reason="The CRO call failed, so the objection was not resolved.",
                evidence_ids=[],
            )
            for item in bear.objections
        ]
        return failed, unresolved, None
    draft = CroDraft.model_validate(result.parsed)
    corpus = evidence_corpus(context.evidence) + "\n" + metric_corpus(context.metrics)
    findings, notes = clean_findings(
        draft.key_findings,
        allowed_ids=set(_ids(context)),
        corpus_numbers=allowed_numbers(corpus),
    )
    dispositions = clean_dispositions(draft, bear.objections, set(_ids(context)))
    return _output("cro", context, draft, findings, notes), dispositions, draft


def _run_standard(name: str, client: GroqLLMClient, context: ResearchContext, corpus: str) -> AgentOutput:
    if name != "quantitative" and not context.evidence:
        return _failed(
            name,
            context,
            "No company evidence was retrieved. No financial or news conclusion was produced.",
            error=None,
            status="ok",
        )
    result = client.generate_structured(
        system=PROMPTS[name],
        user=_packet(context),
        schema=AgentDraft,
    )
    if result.status != "ok" or not result.parsed:
        return _failed(name, context, f"{name} unavailable: {result.status}.", result.status)
    draft = AgentDraft.model_validate(result.parsed)
    findings, notes = clean_findings(
        draft.key_findings,
        allowed_ids=set(_ids(context)),
        corpus_numbers=allowed_numbers(corpus),
    )
    return _output(name, context, draft, findings, notes)


def _output(
    name: str,
    context: ResearchContext,
    draft: AgentDraft,
    findings: list,
    notes: list[str],
) -> AgentOutput:
    fields = draft_lists(draft)
    fields["missing_information"] = [*fields["missing_information"], *notes, *context.limitations]
    confidence = draft.confidence_label
    if not findings and confidence == "HIGH":
        confidence = "LOW"
    return AgentOutput(
        agent_name=name,
        company_id=context.company_id,
        summary=draft.summary,
        key_findings=findings,
        evidence_ids=evidence_union(findings),
        confidence_label=confidence,
        timestamp=_now(),
        **fields,
    )


def _failed(
    name: str,
    context: ResearchContext,
    summary: str,
    error: str | None,
    status: str = "failed",
) -> AgentOutput:
    return AgentOutput(
        agent_name=name,
        company_id=context.company_id,
        summary=summary,
        missing_information=[summary],
        confidence_label="LOW",
        timestamp=_now(),
        status=status,  # type: ignore[arg-type]
        error=error,
    )


def _failed_bear(context: ResearchContext, summary: str, error: str | None = None, status: str = "failed") -> BearOutput:
    base = _failed("bear", context, summary, error, status=status)
    return BearOutput(**base.model_dump(), objections=[])


def _packet(
    context: ResearchContext,
    preliminary: list[AgentOutput] | None = None,
    bear: BearOutput | None = None,
    claims: list[ClaimRecord] | None = None,
) -> str:
    payload: dict[str, object] = {
        "company_id": context.company_id,
        "freshness": context.freshness,
        "limitations": context.limitations,
        "metrics": context.metrics,
        "evidence": [
            {
                "evidence_id": item.evidence_id,
                "document_id": item.document_id,
                "source_type": item.source_type,
                "publication_date": item.publication_date.isoformat() if item.publication_date else None,
                "page_number": item.page_number,
                "section": item.section,
                "text": item.text[:1200],
            }
            for item in context.evidence
        ],
    }
    if preliminary is not None:
        payload["preliminary"] = [item.model_dump(mode="json") for item in preliminary]
    if bear is not None:
        payload["bear"] = bear.model_dump(mode="json")
    if claims is not None:
        payload["claim_verification"] = [item.model_dump(mode="json") for item in claims]
    return json.dumps(payload, default=str)


def _ids(context: ResearchContext) -> list[str]:
    return [item.evidence_id for item in context.evidence]


def _now() -> datetime:
    return datetime.now(UTC)
