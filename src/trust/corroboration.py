"""Count independent sources. Copies of one article are one source."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from src.trust.sources import SourceRecord

Status = str
_TOKEN = re.compile(r"[a-z0-9]+")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_OFFICIAL = {"exchange_filing", "company_ir", "government_rbi"}


class Corroboration(BaseModel):
    status: str
    independent_sources: int
    official_confirmation: bool
    signals: list[str] = Field(default_factory=list)


def corroborate(
    claim_text: str,
    sources: list[SourceRecord],
    *,
    as_of: date,
    stale_days: int = 180,
) -> Corroboration:
    if not sources:
        return Corroboration(status="UNVERIFIED", independent_sources=0, official_confirmation=False, signals=["no_source"])
    clusters = _clusters(sources)
    official = any(source.category in _OFFICIAL for group in clusters for source in group)
    contradictory = _has_contradiction(claim_text, clusters)
    newest = max((source.publication_date for group in clusters for source in group if source.publication_date), default=None)
    stale = newest is not None and (as_of - newest).days > stale_days
    signals: list[str] = []
    if contradictory:
        signals.append("contradictory_numbers")
    if stale:
        signals.append("stale_publication")
    if official and not contradictory:
        status = "OFFICIALLY_CONFIRMED"
    elif contradictory:
        status = "CONTRADICTED"
    elif stale and len(clusters) == 1:
        status = "OUTDATED"
    elif len(clusters) >= 2:
        status = "MULTIPLE_INDEPENDENT_SOURCES"
    elif len(clusters) == 1:
        status = "SINGLE_SOURCE"
    else:
        status = "UNVERIFIED"
    return Corroboration(
        status=status,
        independent_sources=len(clusters),
        official_confirmation=official and not contradictory,
        signals=signals,
    )


def _clusters(sources: list[SourceRecord]) -> list[list[SourceRecord]]:
    clusters: list[list[SourceRecord]] = []
    for source in sources:
        placed = False
        for cluster in clusters:
            if _same_origin(source, cluster[0]):
                cluster.append(source)
                placed = True
                break
        if not placed:
            clusters.append([source])
    return clusters


def _same_origin(left: SourceRecord, right: SourceRecord) -> bool:
    if _canonical(left.provenance) and _canonical(left.provenance) == _canonical(right.provenance):
        return True
    return _jaccard(left.text, right.text) >= 0.85


def _canonical(provenance: str) -> str:
    parsed = urlparse(provenance)
    if not parsed.netloc:
        return provenance.strip().casefold()
    path = parsed.path.rstrip("/")
    return f"{parsed.netloc.lower().removeprefix('www.')}{path}"


def _jaccard(left: str, right: str) -> float:
    a = set(_TOKEN.findall(left.casefold()))
    b = set(_TOKEN.findall(right.casefold()))
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _has_contradiction(claim_text: str, clusters: list[list[SourceRecord]]) -> bool:
    claim_words = set(_TOKEN.findall(claim_text.casefold()))
    number_sets: list[set[str]] = []
    for cluster in clusters:
        text = " ".join(source.text for source in cluster)
        words = set(_TOKEN.findall(text.casefold()))
        if claim_words and not (claim_words & words):
            continue
        numbers = set(_NUMBER.findall(text))
        if numbers:
            number_sets.append(numbers)
    if len(number_sets) < 2:
        return False
    return number_sets[0].isdisjoint(number_sets[1])
