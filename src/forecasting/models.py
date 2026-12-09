"""Fit, calibrate, and score the outperform models.

The stored probability is `predict_proba` from the selected estimator.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.evidence.ledger import new_id
from src.forecasting.attribution import feature_attribution
from src.forecasting.cross_section import ALL_FEATURE_NAMES, CS_FEATURE_NAMES
from src.forecasting.dataset import FEATURE_NAMES, DatasetBuild, Sample
from src.forecasting.metrics import base_rate_brier, brier_bootstrap_ci, brier_score, log_loss
from src.forecasting.schemas import Forecast
from src.forecasting.validation import chronological_split

_MIN_BOOST_ROWS = 500


class FittedForecast:
    def __init__(self, estimator, forecast: Forecast | None, status: str, reason: str) -> None:
        self.estimator = estimator
        self.forecast = forecast
        self.status = status
        self.reason = reason


def fit_forecast(
    dataset: DatasetBuild,
    *,
    benchmark: str,
    horizon: int,
    min_train: int,
    seed: int,
    val_size: int = 40,
    test_size: int = 40,
    n_estimators: int = 100,
) -> FittedForecast:
    if dataset.status != "ok":
        return FittedForecast(None, None, "insufficient", dataset.reason)
    split = chronological_split(dataset.samples, min_train=min_train, val_size=val_size, test_size=test_size)
    if not split.ok:
        return FittedForecast(None, None, "insufficient", split.reason)
    labels = {sample.label for sample in split.train}
    if labels != {0, 1}:
        reason = "The training window contains one class, so no probability model was fit."
        return FittedForecast(None, None, "insufficient", reason)
    feature_names = _feature_names(split.train)
    train_x, train_y = _matrix(split.train, feature_names)
    logistic = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("model", LogisticRegression(max_iter=400, random_state=seed)),
        ]
    )
    logistic.fit(train_x, train_y)
    forest = RandomForestClassifier(
        n_estimators=n_estimators,
        random_state=seed,
        min_samples_leaf=2,
    )
    forest.fit(train_x, train_y)
    candidates: list[tuple[str, str, object]] = [
        ("logistic_regression", "none", logistic),
        ("random_forest", "none", forest),
    ]
    boosting_note = "skipped"
    if len(split.train) >= _MIN_BOOST_ROWS:
        boosting = GradientBoostingClassifier(random_state=seed)
        boosting.fit(train_x, train_y)
        candidates.append(("gradient_boosting", "none", boosting))
        boosting_note = "fit"
    cal_cut = max(15, int(len(split.validation) * 0.7))
    if cal_cut >= len(split.validation) - 5:
        cal_cut = len(split.validation) // 2
    calibrate_rows = split.validation[:cal_cut]
    select_rows = split.validation[cal_cut:]
    calibrated: list[tuple[str, str, object]] = []
    if len(select_rows) >= 8 and len({row.label for row in calibrate_rows}) == 2:
        for name, _method, estimator in list(candidates):
            for method in ("sigmoid", "isotonic"):
                wrapped = _calibrate(estimator, calibrate_rows, method, feature_names)
                if wrapped is not None:
                    calibrated.append((name, method, wrapped))
    pool = candidates + calibrated
    select_x, select_y = _matrix(select_rows, feature_names) if select_rows else (train_x, train_y)
    scored = [
        (name, method, estimator, _brier(estimator, select_x, select_y))
        for name, method, estimator in pool
    ]
    scored.sort(key=lambda item: item[3])
    best_name, best_method, best_estimator, selection_brier = scored[0]
    if best_method != "none":
        refit = _calibrate(
            next(estimator for name, method, estimator in candidates if name == best_name and method == "none"),
            split.validation,
            best_method,
            feature_names,
        )
        if refit is not None:
            best_estimator = refit
    test_x, test_y = _matrix(split.test, feature_names)
    test_probability = _proba(best_estimator, test_x)
    baseline_probability = _proba(logistic, test_x)
    test_brier = brier_score(test_y, test_probability)
    base_brier = base_rate_brier(test_y, train_y)
    boot = brier_bootstrap_ci(test_y, test_probability, seed=seed)
    metrics: dict[str, object] = {
        "selection_brier": selection_brier,
        "test_brier": test_brier,
        "baseline_logistic_test_brier": brier_score(test_y, baseline_probability),
        "base_rate_brier": base_brier,
        "beats_base_rate": bool(test_brier < base_brier),
        "brier_ci_low": boot["ci_low"],
        "brier_ci_high": boot["ci_high"],
        "brier_bootstrap_n": boot["n_boot"],
        "test_log_loss": log_loss(test_y, test_probability),
        "gradient_boosting": boosting_note,
        "train_rows": float(len(split.train)),
        "validation_rows": float(len(split.validation)),
        "test_rows": float(len(split.test)),
        "feature_count": float(len(feature_names)),
        "cross_sectional_features": bool(feature_names == ALL_FEATURE_NAMES),
        "label_horizon_sessions": float(horizon),
        "embargo_note": (
            "Train/validation/test use label_end embargo so overlapping horizon labels "
            "do not leak across splits. Daily rows within a fold still overlap; "
            "bootstrap CI resamples embargoed test rows, not independent events."
        ),
        "calibration_bins": _reliability_bins(test_y, test_probability),
        "feature_attribution": feature_attribution(
            best_estimator if best_method == "none" else logistic,
            split.train,
            feature_names,
            seed=seed,
        ),
    }
    if not metrics["beats_base_rate"]:
        metrics["honesty_note"] = (
            "Model test Brier does not beat the training base-rate constant. "
            "Prefer the reliability curve over any claim of forecast edge."
        )
    if len(set(test_y)) == 2:
        metrics["test_roc_auc"] = float(roc_auc_score(test_y, test_probability))
        metrics["test_precision"] = float(
            precision_score(test_y, [int(value >= 0.5) for value in test_probability], zero_division=0)
        )
        metrics["test_recall"] = float(
            recall_score(test_y, [int(value >= 0.5) for value in test_probability], zero_division=0)
        )
    forecast_sample = _forecast_sample(dataset.samples, split.train[-1].prediction_date, feature_names)
    if forecast_sample is None:
        reason = "No feature row sits after the training window, so no current forecast was stored."
        return FittedForecast(None, None, "insufficient", reason)
    probability = float(_proba(best_estimator, _matrix([forecast_sample], feature_names)[0])[0])
    window = f"{split.train[0].prediction_date.isoformat()}..{split.train[-1].prediction_date.isoformat()}"
    version = hashlib.sha256(
        f"{best_name}|{best_method}|{window}|{seed}|{','.join(feature_names)}".encode()
    ).hexdigest()[:16]
    quality = "ok" if boosting_note == "fit" or boosting_note == "skipped" else "limited"
    if dataset.dropped_incomplete:
        quality = f"limited: {dataset.dropped_incomplete} sessions dropped for incomplete features"
    if not metrics["beats_base_rate"]:
        quality = f"{quality}; no_edge_vs_base_rate"
    forecast = Forecast(
        forecast_id=new_id(),
        company_id=forecast_sample.company_id,
        prediction_date=forecast_sample.prediction_date,
        target_horizon=horizon,
        benchmark=benchmark,
        probability_outperform=probability,
        model_name=best_name,
        model_version=version,
        calibration_method=best_method,
        training_window=window,
        validation_metrics=metrics,
        data_quality_status=quality,
        created_at=datetime.now(timezone.utc),
    )
    return FittedForecast(best_estimator, forecast, "ok", "")


def _feature_names(rows: list[Sample]) -> tuple[str, ...]:
    if rows and all(name in rows[0].features for name in CS_FEATURE_NAMES):
        return ALL_FEATURE_NAMES
    return FEATURE_NAMES


def _forecast_sample(
    samples: list[Sample],
    train_end: object,
    feature_names: tuple[str, ...],
) -> Sample | None:
    eligible = [
        sample
        for sample in samples
        if sample.prediction_date > train_end and all(name in sample.features for name in feature_names)
    ]
    if not eligible:
        return None
    return max(eligible, key=lambda sample: sample.prediction_date)


class _FrozenCalibrator:
    """Apply Platt or isotonic scaling without refitting the base model."""

    def __init__(self, estimator, method: str, calibrator) -> None:
        self.estimator = estimator
        self.method = method
        self.calibrator = calibrator
        self.classes_ = getattr(estimator, "classes_", np.array([0, 1]))

    def predict_proba(self, matrix: np.ndarray) -> np.ndarray:
        raw = np.array(_proba(self.estimator, matrix))
        if self.method == "sigmoid":
            calibrated = self.calibrator.predict_proba(raw.reshape(-1, 1))[:, 1]
        else:
            calibrated = np.clip(self.calibrator.predict(raw), 0.0, 1.0)
        return np.column_stack([1.0 - calibrated, calibrated])


def _calibrate(estimator, rows: list[Sample], method: str, feature_names: tuple[str, ...]):
    labels = {row.label for row in rows}
    if labels != {0, 1}:
        return None
    matrix, target = _matrix(rows, feature_names)
    raw = np.array(_proba(estimator, matrix))
    try:
        if method == "sigmoid":
            calibrator = LogisticRegression(max_iter=200)
            calibrator.fit(raw.reshape(-1, 1), target)
        else:
            # Isotonic regression overfits a validation split of a few dozen rows.
            if len(rows) < 100:
                return None
            calibrator = IsotonicRegression(out_of_bounds="clip")
            calibrator.fit(raw, target)
    except ValueError:
        return None
    return _FrozenCalibrator(estimator, method, calibrator)


def _matrix(rows: list[Sample], feature_names: tuple[str, ...]) -> tuple[np.ndarray, list[int]]:
    matrix = np.array([[row.features[name] for name in feature_names] for row in rows], dtype=float)
    target = [int(row.label or 0) for row in rows]
    return matrix, target


def _proba(estimator, matrix: np.ndarray) -> list[float]:
    raw = estimator.predict_proba(matrix)
    columns = list(getattr(estimator, "classes_", []))
    if not columns and hasattr(estimator, "calibrated_classifiers_"):
        columns = list(estimator.calibrated_classifiers_[0].estimator.classes_)
    positive = columns.index(1) if 1 in columns else raw.shape[1] - 1
    return [float(row[positive]) for row in raw]


def _brier(estimator, matrix: np.ndarray, labels: list[int]) -> float:
    return brier_score(labels, _proba(estimator, matrix))


def _reliability_bins(
    labels: list[int],
    probabilities: list[float],
    *,
    n_bins: int = 10,
) -> list[dict[str, float]]:
    """Mean predicted probability vs observed rate on the chronological test fold."""
    if not labels or len(labels) != len(probabilities):
        return []
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins: list[dict[str, float]] = []
    for index in range(n_bins):
        low = float(edges[index])
        high = float(edges[index + 1])
        selected = [
            (label, probability)
            for label, probability in zip(labels, probabilities, strict=True)
            if (probability >= low and probability < high) or (index == n_bins - 1 and probability == 1.0)
        ]
        if not selected:
            continue
        mean_probability = sum(probability for _label, probability in selected) / len(selected)
        observed_rate = sum(label for label, _probability in selected) / len(selected)
        bins.append(
            {
                "bin_left": low,
                "bin_right": high,
                "mean_predicted": float(mean_probability),
                "observed_rate": float(observed_rate),
                "count": float(len(selected)),
            }
        )
    return bins


