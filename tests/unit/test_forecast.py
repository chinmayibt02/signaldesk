"""Forecast dataset, chronological validation, and model probabilities."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from src.config.settings import Settings
from src.data.providers.base import Freshness, PriceBar
from src.forecasting.dataset import build_dataset
from src.forecasting.explain import explain_forecast
from src.forecasting.cross_section import enrich_cross_section
from src.forecasting.metrics import base_rate_brier, brier_bootstrap_ci, brier_score
from src.forecasting.models import fit_forecast
from src.forecasting.store import ForecastStore
from src.forecasting.validation import chronological_split
from src.llm.client import GroqLLMClient


class Completion:
    def __init__(self, content: str) -> None:
        self.id = "chatcmpl-forecast"
        self.choices = [type("Choice", (), {"message": type("Message", (), {"content": content})()})()]


def _bars(n: int = 170) -> tuple[list[PriceBar], list[PriceBar]]:
    stock_price = Decimal("100")
    bench_price = Decimal("100")
    stock: list[PriceBar] = []
    bench: list[PriceBar] = []
    day = date(2020, 1, 1)
    for index in range(n):
        if (index // 8) % 2 == 0:
            stock_price += Decimal("1.5")
            bench_price += Decimal("0.4")
        else:
            stock_price += Decimal("0.2")
            bench_price += Decimal("1.2")
        stock.append(_bar("RELIANCE.NS", day, stock_price))
        bench.append(_bar("^NSEI", day, bench_price))
        day += timedelta(days=1)
    return stock, bench


def _bar(ticker: str, day: date, price: Decimal) -> PriceBar:
    return PriceBar(
        ticker=ticker,
        bar_date=day,
        close=price,
        adj_close=price,
        volume=Decimal("1000") + Decimal(day.day),
        provider="fixture",
        retrieved_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        freshness=Freshness.HISTORICAL,
    )


def _fit_args(dataset):
    return fit_forecast(
        dataset,
        benchmark="^NSEI",
        horizon=5,
        min_train=30,
        seed=42,
        val_size=16,
        test_size=12,
        n_estimators=20,
    )


def test_features_ignore_future_prices_and_labels_use_them():
    stock, bench = _bars()
    original = build_dataset(stock, bench, "RELIANCE.NS", horizon=5, lookback=60)
    changed_stock = [bar.model_copy(deep=True) for bar in stock]
    changed_stock[-1] = changed_stock[-1].model_copy(update={"adj_close": Decimal("1"), "close": Decimal("1")})
    changed = build_dataset(changed_stock, bench, "RELIANCE.NS", horizon=5, lookback=60)
    assert original.samples[0].features == changed.samples[0].features
    early = next(sample for sample in original.samples if sample.label_end == stock[-1].bar_date)
    moved = next(sample for sample in changed.samples if sample.prediction_date == early.prediction_date)
    assert early.features == moved.features
    assert moved.label == 0


def test_null_price_is_not_filled():
    stock, bench = _bars(80)
    stock[70] = stock[70].model_copy(update={"adj_close": None})
    built = build_dataset(stock, bench, "RELIANCE.NS", horizon=5, lookback=60)
    assert all(sample.prediction_date != stock[70].bar_date for sample in built.samples)
    assert built.dropped_incomplete > 0


def test_missing_benchmark_does_not_invent_a_target():
    stock, _bench = _bars(80)
    built = build_dataset(stock, [], "RELIANCE.NS", horizon=5, lookback=60)
    assert built.status == "insufficient"
    assert built.samples == []
    fitted = _fit_args(built)
    assert fitted.status == "insufficient"
    assert fitted.forecast is None


def test_chronological_split_embargo():
    stock, bench = _bars()
    built = build_dataset(stock, bench, "RELIANCE.NS", horizon=5, lookback=60)
    split = chronological_split(built.samples, min_train=30, val_size=16, test_size=12)
    assert split.ok
    assert split.train[-1].prediction_date < split.validation[0].prediction_date < split.test[0].prediction_date
    assert split.train[-1].label_end is not None
    assert split.train[-1].label_end < split.validation[0].prediction_date
    assert split.validation[-1].label_end is not None
    assert split.validation[-1].label_end < split.test[0].prediction_date


def test_brier_score_known_values():
    assert brier_score([1, 0], [1.0, 0.0]) == 0
    assert brier_score([1, 0], [0.5, 0.5]) == 0.25
    assert base_rate_brier([1, 0, 1, 1], [1, 1, 0, 1]) == brier_score([1, 0, 1, 1], [0.75] * 4)
    boot = brier_bootstrap_ci([1, 0, 1, 0], [0.8, 0.2, 0.7, 0.3], n_boot=200, seed=7)
    assert boot["ci_low"] <= boot["brier"] <= boot["ci_high"]


def test_model_probability_is_reproducible_and_persisted(tmp_path):
    stock, bench = _bars()
    dataset = build_dataset(stock, bench, "RELIANCE.NS", horizon=5, lookback=60)
    first = _fit_args(dataset)
    second = _fit_args(dataset)
    assert first.status == "ok"
    assert first.forecast is not None and second.forecast is not None
    assert first.forecast.probability_outperform == second.forecast.probability_outperform
    assert first.forecast.model_name
    metrics = first.forecast.validation_metrics
    assert "test_brier" in metrics
    assert "base_rate_brier" in metrics
    assert "brier_ci_low" in metrics and "brier_ci_high" in metrics
    assert isinstance(metrics["feature_attribution"], list)
    assert metrics["gradient_boosting"] == "skipped"
    bins = metrics["calibration_bins"]
    assert isinstance(bins, list)
    assert bins
    assert {"mean_predicted", "observed_rate", "count"} <= set(bins[0])
    store = ForecastStore(tmp_path / "forecast.sqlite", tmp_path / "models")
    saved = store.save(first)
    loaded = store.load_estimator(saved.model_version)
    from src.forecasting.dataset import FEATURE_NAMES
    import numpy as np

    latest = dataset.samples[-1]
    matrix = np.array([[latest.features[name] for name in FEATURE_NAMES]], dtype=float)
    replayed = float(loaded.predict_proba(matrix)[0][1])
    assert replayed == saved.probability_outperform
    store.record_outcome(saved.forecast_id, 1, date(2024, 2, 1))
    assert store.get(saved.forecast_id) is not None


def test_cross_sectional_features_enrich_and_fit():
    from src.forecasting.dataset import FEATURE_NAMES, DatasetBuild

    stock_a, bench = _bars(180)
    stock_b_raw, _ = _bars(180)
    stock_b = [bar.model_copy(update={"ticker": "TCS.NS"}) for bar in stock_b_raw]
    built_a = build_dataset(stock_a, bench, "RELIANCE.NS", horizon=5, lookback=60)
    built_b = build_dataset(stock_b, bench, "TCS.NS", horizon=5, lookback=60)
    assert built_a.status == "ok" and built_b.status == "ok"
    panel = enrich_cross_section(built_a.samples + built_b.samples)
    assert all("ret_20_cs_rank" in sample.features for sample in panel)
    company = [sample for sample in panel if sample.company_id == "RELIANCE.NS"]
    fitted = _fit_args(
        DatasetBuild(
            status="ok",
            reason="",
            samples=company,
            labelled_rows=sum(1 for sample in company if sample.label is not None),
            dropped_incomplete=0,
        )
    )
    assert fitted.status == "ok"
    assert fitted.forecast is not None
    assert fitted.forecast.validation_metrics["cross_sectional_features"] is True
    assert fitted.forecast.validation_metrics["feature_count"] > len(FEATURE_NAMES)


def test_explanation_must_keep_the_model_probability(tmp_path):
    stock, bench = _bars()
    fitted = _fit_args(build_dataset(stock, bench, "RELIANCE.NS", horizon=5, lookback=60))
    assert fitted.forecast is not None
    token = f"{fitted.forecast.probability_outperform:.6f}"
    brier = f"{float(fitted.forecast.validation_metrics['test_brier']):.6f}"
    client = GroqLLMClient(
        Settings(groq_api_key="test-key", llm_model="unit-test-model", llm_max_retries=0),
        lambda **kwargs: Completion(f"The model probability is {token}. Brier score {brier}. This is not advice."),
    )
    explanation = explain_forecast(client, fitted.forecast)
    assert explanation.status == "ok"
    assert explanation.text is not None and token in explanation.text
    altered = GroqLLMClient(
        Settings(groq_api_key="test-key", llm_model="unit-test-model", llm_max_retries=0),
        lambda **kwargs: Completion("The probability is 0.990000 and the thesis is bullish."),
    )
    rejected = explain_forecast(altered, fitted.forecast)
    assert rejected.status == "rejected"
    assert f"{fitted.forecast.probability_outperform:.6f}" == token
