"""Persist model versions, forecasts, and later outcomes."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from src.forecasting.schemas import Forecast

if TYPE_CHECKING:
    from src.forecasting.models import FittedForecast

SCHEMA = """
CREATE TABLE IF NOT EXISTS model_versions (
    model_version TEXT PRIMARY KEY,
    model_name TEXT NOT NULL,
    feature_definitions TEXT NOT NULL,
    training_window TEXT NOT NULL,
    validation_metrics TEXT NOT NULL,
    artifact_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecasts (
    forecast_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    prediction_date TEXT NOT NULL,
    target_horizon INTEGER NOT NULL,
    benchmark TEXT NOT NULL,
    probability_outperform TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    calibration_method TEXT NOT NULL,
    training_window TEXT NOT NULL,
    validation_metrics TEXT NOT NULL,
    data_quality_status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_outcomes (
    forecast_id TEXT PRIMARY KEY,
    actual_label INTEGER,
    observed_on TEXT NOT NULL,
    FOREIGN KEY (forecast_id) REFERENCES forecasts(forecast_id)
);
"""


class ForecastStore:
    def __init__(self, db_path: Path, model_dir: Path) -> None:
        self.db_path = db_path
        self.model_dir = model_dir
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def save(self, fitted: FittedForecast) -> Forecast:
        import joblib

        from src.forecasting.cross_section import ALL_FEATURE_NAMES
        from src.forecasting.dataset import FEATURE_NAMES

        if fitted.status != "ok" or fitted.forecast is None or fitted.estimator is None:
            raise ValueError(fitted.reason or "no_forecast_to_store")
        forecast = fitted.forecast
        artifact = self.model_dir / f"{forecast.model_version}.joblib"
        feature_names = (
            ALL_FEATURE_NAMES
            if forecast.validation_metrics.get("cross_sectional_features")
            else FEATURE_NAMES
        )
        joblib.dump(
            {
                "estimator": fitted.estimator,
                "feature_names": list(feature_names),
                "model_name": forecast.model_name,
            },
            artifact,
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO model_versions (
                    model_version, model_name, feature_definitions, training_window,
                    validation_metrics, artifact_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    forecast.model_version,
                    forecast.model_name,
                    json.dumps(list(feature_names)),
                    forecast.training_window,
                    json.dumps(forecast.validation_metrics),
                    str(artifact),
                    forecast.created_at.isoformat(),
                ),
            )
            connection.execute(
                """
                INSERT INTO forecasts (
                    forecast_id, company_id, prediction_date, target_horizon, benchmark,
                    probability_outperform, model_name, model_version, calibration_method,
                    training_window, validation_metrics, data_quality_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    forecast.forecast_id,
                    forecast.company_id,
                    forecast.prediction_date.isoformat(),
                    forecast.target_horizon,
                    forecast.benchmark,
                    f"{forecast.probability_outperform:.10f}",
                    forecast.model_name,
                    forecast.model_version,
                    forecast.calibration_method,
                    forecast.training_window,
                    json.dumps(forecast.validation_metrics),
                    forecast.data_quality_status,
                    forecast.created_at.isoformat(),
                ),
            )
        return forecast

    def load_estimator(self, model_version: str):
        import joblib

        with self._connect() as connection:
            row = connection.execute(
                "SELECT artifact_path FROM model_versions WHERE model_version = ?",
                (model_version,),
            ).fetchone()
        if row is None:
            return None
        payload = joblib.load(row["artifact_path"])
        return payload["estimator"]

    def get(self, forecast_id: str) -> Forecast | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM forecasts WHERE forecast_id = ?", (forecast_id,)).fetchone()
        if row is None:
            return None
        return self._forecast_from_row(row)

    def latest(self, company_id: str) -> Forecast | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM forecasts
                WHERE company_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (company_id,),
            ).fetchone()
        if row is None:
            return None
        return self._forecast_from_row(row)

    def _forecast_from_row(self, row: sqlite3.Row) -> Forecast:
        return Forecast(
            forecast_id=row["forecast_id"],
            company_id=row["company_id"],
            prediction_date=date.fromisoformat(row["prediction_date"]),
            target_horizon=int(row["target_horizon"]),
            benchmark=row["benchmark"],
            probability_outperform=float(row["probability_outperform"]),
            model_name=row["model_name"],
            model_version=row["model_version"],
            calibration_method=row["calibration_method"],
            training_window=row["training_window"],
            validation_metrics=json.loads(row["validation_metrics"]),
            data_quality_status=row["data_quality_status"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def record_outcome(self, forecast_id: str, actual_label: int | None, observed_on: date) -> None:
        if self.get(forecast_id) is None:
            raise KeyError(forecast_id)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO forecast_outcomes (forecast_id, actual_label, observed_on)
                VALUES (?, ?, ?)
                """,
                (forecast_id, actual_label, observed_on.isoformat()),
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection
