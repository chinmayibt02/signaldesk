"""Flag suspicious language. An unverified claim is not marked false."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from src.trust.corroboration import Corroboration
from src.trust.sources import SourceRecord

_ANONYMOUS = re.compile(r"\b(anonymous|sources say|people familiar|unconfirmed tip)\b", re.I)
_FRAUD = re.compile(r"\b(fraud|scam|ponzi|embezzle)\b", re.I)
_SENSATIONAL = re.compile(r"\b(shock(?:ing)?|must buy|guaranteed|explode|crash imminent)\b", re.I)


class RumourAssessment(BaseModel):
    status: str
    signals: list[str] = Field(default_factory=list)
    proven_false: bool = False
    explanation: str = ""


def assess_rumour(sources: list[SourceRecord], corroboration: Corroboration) -> RumourAssessment:
    signals: list[str] = []
    blob = "\n".join(source.text for source in sources)
    if any(source.publisher.strip().casefold() in {"", "anonymous"} for source in sources) or _ANONYMOUS.search(blob):
        signals.append("anonymous_or_unnamed")
    if _FRAUD.search(blob):
        signals.append("unsupported_fraud_language")
    if _SENSATIONAL.search(blob):
        signals.append("sensational_language")
    if any(not source.provenance for source in sources):
        signals.append("no_original_provenance")
    if not corroboration.official_confirmation:
        signals.append("no_official_confirmation")
    if "contradictory_numbers" in corroboration.signals:
        signals.append("contradictory_reporting")
    if corroboration.independent_sources <= 1 and len(sources) > 1:
        signals.append("repeated_single_origin")
    official_conflict = corroboration.status == "CONTRADICTED" and any(
        source.category in {"exchange_filing", "company_ir", "government_rbi"} for source in sources
    )
    if official_conflict:
        status = "CONTRADICTED"
        proven = True
    elif signals:
        status = "SUSPICIOUS_UNVERIFIED"
        proven = False
    else:
        status = "UNVERIFIED" if corroboration.status == "UNVERIFIED" else "NO_FLAG"
        proven = False
    explanation = (
        "An official source conflicts with the claim."
        if proven
        else "The claim is unverified. Lack of confirmation is not proof that it is false."
    )
    return RumourAssessment(status=status, signals=signals, proven_false=proven, explanation=explanation)
