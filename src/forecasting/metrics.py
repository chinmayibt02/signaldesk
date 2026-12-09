"""Scoring functions for probability forecasts."""

from __future__ import annotations

import math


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
