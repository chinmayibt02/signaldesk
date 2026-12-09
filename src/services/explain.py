"""Plain-language helpers for first-time investors. No Groq calls."""

from __future__ import annotations

from src.research.schemas import ResearchReport

GUARDRAIL_LINES = (
    "Signal Desk is an educational research prototype. It is not investment advice.",
    "It does not tell you to buy or sell real securities.",
    "Portfolio actions here are paper trades only — no broker and no real money.",
    "Forecast probabilities come from a statistical model and are not guarantees.",
    "Some evidence may be incomplete, outdated, or unverified.",
)


def guardrail_markdown() -> str:
    return "\n".join(f"- {line}" for line in GUARDRAIL_LINES)


def plain_language_research(report: ResearchReport) -> dict[str, str | list[str]]:
    """Build a short plain-language brief from an existing research report."""
    verified = report.verified_claims[:3] if report.verified_claims else ["No claims were marked verified."]
    unverified = (
        report.unverified_claims[:3]
        if report.unverified_claims
        else ["No unverified claims were listed."]
    )
    missing = (
        report.missing_information[:3]
        if report.missing_information
        else ["No gaps were recorded."]
    )
    bullets = [
        f"Optimistic view: {_clip(report.bull_case)}",
        f"Cautious view: {_clip(report.bear_case)}",
        f"Verified points: {'; '.join(verified)}",
        f"Still uncertain: {'; '.join(unverified)}",
        f"What we still lack: {'; '.join(missing)}",
    ]
    if report.disagreements:
        bullets.append(f"Open disagreements: {'; '.join(report.disagreements[:2])}")
    return {
        "headline": _clip(report.cro_synthesis, limit=400),
        "bullets": bullets,
    }


def _clip(text: str, limit: int = 220) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned or "Not available."
    return cleaned[: limit - 1].rstrip() + "…"
