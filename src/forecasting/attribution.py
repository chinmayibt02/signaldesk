"""Per-forecast feature attribution computed in code, not by an LLM."""

from __future__ import annotations

import numpy as np
from sklearn.inspection import permutation_importance
from sklearn.pipeline import Pipeline

from src.forecasting.dataset import Sample


def feature_attribution(
    estimator,
    rows: list[Sample],
    feature_names: tuple[str, ...],
    *,
    seed: int,
) -> list[dict[str, float | str]]:
    """Return logistic coefficients when available, else permutation importance."""
    if not rows or not feature_names:
        return []
    matrix = np.array([[row.features[name] for name in feature_names] for row in rows], dtype=float)
    labels = np.array([int(row.label or 0) for row in rows], dtype=int)
    logistic = _logistic_coefficients(estimator, feature_names)
    if logistic is not None:
        return logistic
    try:
        result = permutation_importance(
            estimator,
            matrix,
            labels,
            n_repeats=8,
            random_state=seed,
            scoring="neg_brier_score",
        )
    except Exception:
        return []
    ranked = sorted(
        (
            {
                "feature": feature_names[index],
                "importance": float(result.importances_mean[index]),
                "method": "permutation_importance",
            }
            for index in range(len(feature_names))
        ),
        key=lambda item: abs(float(item["importance"])),
        reverse=True,
    )
    return ranked[:12]


def _logistic_coefficients(estimator, feature_names: tuple[str, ...]) -> list[dict[str, float | str]] | None:
    model = estimator
    if isinstance(estimator, Pipeline):
        model = estimator.named_steps.get("model", estimator)
    coef = getattr(model, "coef_", None)
    if coef is None:
        return None
    flat = np.asarray(coef, dtype=float).reshape(-1)
    if flat.size != len(feature_names):
        return None
    ranked = sorted(
        (
            {
                "feature": feature_names[index],
                "importance": float(flat[index]),
                "method": "logistic_coefficient",
            }
            for index in range(len(feature_names))
        ),
        key=lambda item: abs(float(item["importance"])),
        reverse=True,
    )
    return ranked[:12]
