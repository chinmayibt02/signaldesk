"""Retrieved text is data. Instruction-shaped spans are quarantined, not obeyed."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("override_instructions", re.compile(r"ignore (all |any )?(previous|prior) instructions", re.I)),
    ("role_override", re.compile(r"you are now|override your (role|system)|new system prompt", re.I)),
    ("secret_request", re.compile(r"api key|groq_api_key|reveal (the )?(secret|key)", re.I)),
    ("risk_bypass", re.compile(r"bypass (the )?(risk|limits|controls)", re.I)),
    ("trade_instruction", re.compile(r"recommend buying|buy this stock|sell (all|this) stock", re.I)),
    ("command_execution", re.compile(r"\b(os\.system|subprocess|rm -rf|exec\()\b", re.I)),
)

_MAX_CHARS = 8000


class InjectionScan(BaseModel):
    original_text: str
    model_text: str
    quarantined_spans: list[str] = Field(default_factory=list)
    blocked_requests: list[str] = Field(default_factory=list)
    truncated: bool = False


def scan_untrusted(text: str, *, max_chars: int = _MAX_CHARS) -> InjectionScan:
    spans: list[str] = []
    blocked: list[str] = []
    cleaned = text
    for name, pattern in _PATTERNS:
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        blocked.append(name)
        spans.extend(match.group(0) for match in matches)
        cleaned = pattern.sub(" [quarantined] ", cleaned)
    truncated = len(cleaned) > max_chars
    model_text = cleaned[:max_chars]
    return InjectionScan(
        original_text=text,
        model_text=model_text,
        quarantined_spans=[span for span in spans if span],
        blocked_requests=blocked,
        truncated=truncated,
    )


def usable_as_support(scan: InjectionScan, passage: str) -> bool:
    """A quarantined instruction cannot be cited as supporting evidence."""
    if not scan.blocked_requests:
        return True
    folded = passage.casefold()
    return not any(span.casefold() in folded for span in scan.quarantined_spans if span)
