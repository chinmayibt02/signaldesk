"""Scoring functions for probability forecasts."""

from __future__ import annotations

import math
from random import Random


def brier_score(labels: list[int], probabilities: list[float]) -> float:
    if not labels or len(labels) != len(probabilities):
        raise ValueError("labels and probabilities must be the same non-empty length")
    total = 0.0
    for label, probability in zip(labels, probabilities, strict=True):
        total += (probability - label) ** 2
    return total / len(labels)


def log_loss(labels: list[int], probabilities: list[float]) -> float:
    if not labels or len(labels) != len(probabilities):
        raise ValueError("labels and probabilities must be the same non-empty length")
    total = 0.0
    for label, probability in zip(labels, probabilities, strict=True):
        clipped = min(max(probability, 1e-6), 1 - 1e-6)
        total += -(label * math.log(clipped) + (1 - label) * math.log(1 - clipped))
    return total / len(labels)


def base_rate_brier(labels: list[int], train_labels: list[int]) -> float:
    """Brier score of always predicting the training-set positive rate."""
    if not labels or not train_labels:
        raise ValueError("labels and train_labels must be non-empty")
    rate = sum(train_labels) / len(train_labels)
    return brier_score(labels, [rate] * len(labels))


def brier_bootstrap_ci(
    labels: list[int],
    probabilities: list[float],
    *,
    n_boot: int = 400,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, float]:
    """Bootstrap percentile CI for Brier on the chronological test fold.

    Within-fold daily labels still overlap in calendar time. The CI reflects
    resampling of the embargoed test rows, not independent 20-day events.
    """
    if not labels or len(labels) != len(probabilities):
        raise ValueError("labels and probabilities must be the same non-empty length")
    point = brier_score(labels, probabilities)
    rng = Random(seed)
    scores: list[float] = []
    n = len(labels)
    for _ in range(n_boot):
        picks = [rng.randrange(n) for _ in range(n)]
        boot_labels = [labels[index] for index in picks]
        boot_probs = [probabilities[index] for index in picks]
        scores.append(brier_score(boot_labels, boot_probs))
    scores.sort()
    low_index = int((alpha / 2) * (n_boot - 1))
    high_index = int((1 - alpha / 2) * (n_boot - 1))
    return {
        "brier": point,
        "ci_low": scores[low_index],
        "ci_high": scores[high_index],
        "n": float(n),
        "n_boot": float(n_boot),
        "alpha": alpha,
    }
