"""Measurable citation faithfulness on a labelled claim set.

Scores the deterministic citation hard-checks (including numbers-in-span).
Also reports a naive name-overlap ablation that would over-accept weak citations.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from src.evidence.citation_validator import extract_numbers, numbers_in_span

Label = Literal["supported", "unsupported", "partial", "contradicted"]


class FaithfulnessCase(BaseModel):
    id: str
    label: Label
    company_id: str
    claim_text: str
    passage: str
    adversarial: bool = False


class FaithfulnessReport(BaseModel):
    n_cases: int
    citation_validity_rate: float
    precision_supported: float
    recall_supported: float
    adversarial_catch_rate: float
    naive_precision_supported: float
    ablation_note: str
    by_label: dict[str, dict[str, float]] = Field(default_factory=dict)


def load_labelled_claims(path: Path) -> list[FaithfulnessCase]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [FaithfulnessCase.model_validate(item) for item in payload["claims"]]


def predict_label(claim_text: str, passage: str, company_id: str) -> Label:
    """Map hard citation checks onto the labelled taxonomy without calling Groq."""
    numbers_ok, missing = numbers_in_span(claim_text, passage)
    claim_numbers = extract_numbers(claim_text)
    passage_numbers = set(extract_numbers(passage))
    words = _content_words(claim_text, company_id) & _content_words(passage, company_id)
    if claim_numbers:
        matched = [number for number in claim_numbers if number in passage_numbers]
        if not matched:
            # Opposite polarity with same digits still fails number+word support.
            return "unsupported"
        if missing:
            return "partial"
        if len(words) >= 1:
            # Same numbers but opposite wording (profit vs loss) → contradicted-ish.
            if _polarity_conflict(claim_text, passage):
                return "contradicted"
            return "supported"
        return "unsupported"
    if len(words) >= 2:
        return "supported"
    return "unsupported"


def naive_name_predict(claim_text: str, passage: str, company_id: str) -> Label:
    """Weak ablation: accept when the company token or any shared word appears."""
    company_token = company_id.split(".")[0].casefold()
    if company_token and company_token in passage.casefold():
        return "supported"
    if _content_words(claim_text, company_id) & _content_words(passage, company_id):
        return "supported"
    return "unsupported"


def evaluate_labelled_claims(path: Path) -> FaithfulnessReport:
    cases = load_labelled_claims(path)
    preds = [predict_label(case.claim_text, case.passage, case.company_id) for case in cases]
    naive = [naive_name_predict(case.claim_text, case.passage, case.company_id) for case in cases]
    labels = [case.label for case in cases]
    validity = sum(1 for pred, truth in zip(preds, labels, strict=True) if pred == truth) / len(cases)
    precision, recall = _precision_recall(preds, labels, positive="supported")
    naive_precision, _naive_recall = _precision_recall(naive, labels, positive="supported")
    adversarial = [case for case in cases if case.adversarial]
    caught = 0
    for case in adversarial:
        pred = predict_label(case.claim_text, case.passage, case.company_id)
        if case.label in {"unsupported", "contradicted"} and pred != "supported":
            caught += 1
        elif case.label == "partial" and pred != "supported":
            caught += 1
    by_label: dict[str, dict[str, float]] = {}
    for name in ("supported", "unsupported", "partial", "contradicted"):
        subset = [(pred, truth) for pred, truth in zip(preds, labels, strict=True) if truth == name]
        if not subset:
            continue
        by_label[name] = {
            "n": float(len(subset)),
            "accuracy": sum(1 for pred, truth in subset if pred == truth) / len(subset),
        }
    return FaithfulnessReport(
        n_cases=len(cases),
        citation_validity_rate=validity,
        precision_supported=precision,
        recall_supported=recall,
        adversarial_catch_rate=(caught / len(adversarial)) if adversarial else 0.0,
        naive_precision_supported=naive_precision,
        ablation_note=(
            "Hard citation checks require every claim number to appear in the passage. "
            "The naive ablation accepts weak name/word overlap and overstates support. "
            "Multi-agent research keeps only citation-validated evidence ids; a single LLM "
            "that invents citations would fail these hard checks."
        ),
        by_label=by_label,
    )


def _precision_recall(preds: list[Label], labels: list[Label], *, positive: Label) -> tuple[float, float]:
    tp = sum(1 for pred, truth in zip(preds, labels, strict=True) if pred == positive and truth == positive)
    fp = sum(1 for pred, truth in zip(preds, labels, strict=True) if pred == positive and truth != positive)
    fn = sum(1 for pred, truth in zip(preds, labels, strict=True) if pred != positive and truth == positive)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    return precision, recall


def _polarity_conflict(claim_text: str, passage: str) -> bool:
    claim = claim_text.casefold()
    passage_l = passage.casefold()
    loss_words = ("loss", "decline", "fell", "negative")
    profit_words = ("profit", "growth", "rose", "positive")
    claim_loss = any(word in claim for word in loss_words)
    claim_profit = any(word in claim for word in profit_words)
    passage_loss = any(word in passage_l for word in loss_words)
    passage_profit = any(word in passage_l for word in profit_words)
    return (claim_loss and passage_profit) or (claim_profit and passage_loss)


def _content_words(text: str, company_id: str) -> set[str]:
    company = set(re.findall(r"[a-z0-9]+", company_id.casefold()))
    words = set(re.findall(r"[a-z]{3,}", text.casefold()))
    stop = {"the", "and", "for", "was", "with", "from", "that", "this", "crore", "reported", "company"}
    return words - stop - company
