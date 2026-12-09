"""Drop model output that is not grounded in the supplied packet."""

from __future__ import annotations

import re

from src.research.schemas import (
    AgentDraft,
    BearDraft,
    BearOutput,
    CroDraft,
    KeyFinding,
    Objection,
    ObjectionDisposition,
)

_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def allowed_numbers(corpus: str) -> set[str]:
    return set(_NUMBER.findall(corpus))


def finding_supported(text: str, corpus_numbers: set[str]) -> bool:
    numbers = set(_NUMBER.findall(text))
    return numbers <= corpus_numbers


def clean_findings(
    findings: list[KeyFinding],
    *,
    allowed_ids: set[str],
    corpus_numbers: set[str],
) -> tuple[list[KeyFinding], list[str]]:
    kept: list[KeyFinding] = []
    notes: list[str] = []
    for finding in findings:
        ids = [evidence_id for evidence_id in finding.evidence_ids if evidence_id in allowed_ids]
        if finding.evidence_ids and not ids:
            notes.append("Dropped a finding whose evidence ids were not in the retrieved set.")
            continue
        if finding.claim_kind == "fact" and not finding_supported(finding.text, corpus_numbers):
            notes.append("Dropped a factual finding whose figures were not in the supplied packet.")
            continue
        if not finding_supported(finding.text, corpus_numbers):
            notes.append("Removed figures that were not in the supplied packet from a finding.")
            text = _strip_unknown_numbers(finding.text, corpus_numbers)
            if not text.strip():
                continue
            finding = finding.model_copy(update={"text": text, "evidence_ids": ids})
        else:
            finding = finding.model_copy(update={"evidence_ids": ids})
        kept.append(finding)
    return kept, notes


def _strip_unknown_numbers(text: str, corpus_numbers: set[str]) -> str:
    def replace(match: re.Match[str]) -> str:
        return match.group(0) if match.group(0) in corpus_numbers else ""

    return _NUMBER.sub(replace, text).strip()


def evidence_union(findings: list[KeyFinding]) -> list[str]:
    seen: list[str] = []
    for finding in findings:
        for evidence_id in finding.evidence_ids:
            if evidence_id not in seen:
                seen.append(evidence_id)
    return seen


def clean_objections(objections: list[Objection], allowed_ids: set[str]) -> list[Objection]:
    cleaned: list[Objection] = []
    for objection in objections:
        cleaned.append(
            objection.model_copy(
                update={
                    "evidence_ids": [item for item in objection.evidence_ids if item in allowed_ids],
                }
            )
        )
    return cleaned


def clean_dispositions(
    draft: CroDraft,
    objections: list[Objection],
    allowed_ids: set[str],
) -> list[ObjectionDisposition]:
    """Keep one disposition per real objection. Do not add objections the bear did not make."""
    by_text = {item.objection: item for item in draft.dispositions}
    results: list[ObjectionDisposition] = []
    for objection in objections:
        proposed = by_text.get(objection.objection)
        if proposed is None:
            results.append(
                ObjectionDisposition(
                    objection=objection.objection,
                    disposition="UNRESOLVED",
                    reason="The CRO did not classify this objection.",
                    evidence_ids=[],
                )
            )
            continue
        ids = [item for item in proposed.evidence_ids if item in allowed_ids]
        disposition = proposed.disposition
        reason = proposed.reason.strip()
        if disposition == "REJECTED_WITH_EVIDENCE" and (not ids or not reason):
            disposition = "UNRESOLVED"
            reason = reason or "Rejection had no retrieved evidence."
        if not reason:
            disposition = "UNRESOLVED"
            reason = "No reason was given."
        results.append(
            ObjectionDisposition(
                objection=objection.objection,
                disposition=disposition,
                reason=reason,
                evidence_ids=ids,
            )
        )
    return results


def draft_lists(draft: AgentDraft) -> dict[str, list[str]]:
    return {
        "positive_factors": list(draft.positive_factors),
        "negative_factors": list(draft.negative_factors),
        "risks": list(draft.risks),
        "assumptions": list(draft.assumptions),
        "missing_information": list(draft.missing_information),
    }
