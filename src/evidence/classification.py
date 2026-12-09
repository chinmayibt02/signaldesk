"""Classify documents with rules first. Groq is used only when the rules tie or miss."""

from __future__ import annotations

import logging

from pydantic import BaseModel

from src.evidence.chunking import normalize_text
from src.llm.client import GroqLLMClient
from src.llm.schemas import DOCUMENT_TYPES, DocumentClassificationResult

logger = logging.getLogger("signal_desk.evidence")

_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("annual_report", ("annual report", "integrated annual report")),
    ("quarterly_results", ("quarterly results", "unaudited financial results", "financial results for the quarter")),
    ("earnings_call_transcript", ("earnings call", "conference call transcript", "earnings transcript")),
    ("exchange_filing", ("shareholding pattern", "regulation 30", "listing regulation")),
    ("corporate_announcement", ("press release", "corporate announcement")),
    ("macro", ("reserve bank of india", "monetary policy", "repo rate")),
)


class Classification(BaseModel):
    document_type: str
    method: str
    reason: str


def classify_document(
    *,
    title: str | None,
    text: str,
    source_kind: str,
    client: GroqLLMClient | None = None,
) -> Classification:
    haystack = normalize_text(f"{title or ''}\n{text}").casefold()
    scores = {name: sum(1 for phrase in phrases if phrase in haystack) for name, phrases in _RULES}
    best = max(scores.values(), default=0)
    winners = [name for name, score in scores.items() if score == best and score > 0]
    if len(winners) == 1:
        return Classification(document_type=winners[0], method="rules", reason=f"matched {winners[0]}")
    if source_kind == "rss" and not winners:
        return Classification(document_type="news_article", method="rules", reason="rss entry")
    if client is None:
        return Classification(document_type="other", method="unresolved", reason="no deterministic category")
    excerpt = normalize_text(text)[:2000]
    result = client.complete_structured(
        system=(
            "Choose one document_type from the schema. "
            "Use only the supplied title and excerpt. "
            "Do not invent a title, date, URL, or financial figure."
        ),
        user=f"source_kind: {source_kind}\ntitle: {title or ''}\nexcerpt: {excerpt}",
        schema=DocumentClassificationResult,
    )
    parsed = result.parsed or {}
    document_type = parsed.get("document_type")
    if result.status != "ok" or document_type not in DOCUMENT_TYPES:
        logger.info("classification_unresolved groq_status=%s", result.status)
        return Classification(
            document_type="other",
            method="unresolved",
            reason=result.error or "groq_classification_rejected",
        )
    return Classification(
        document_type=str(document_type),
        method="groq",
        reason=str(parsed.get("reason") or "groq"),
    )
