"""Forecast records. The probability field is written only by the fitted model."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class Forecast(BaseModel):
    forecast_id: str
    company_id: str
    prediction_date: date
    target_horizon: int
    benchmark: str
    probability_outperform: float
    model_name: str
    model_version: str
    calibration_method: str
    training_window: str
    validation_metrics: dict[str, float | str] = Field(default_factory=dict)
    data_quality_status: str
    created_at: datetime


class ForecastExplanation(BaseModel):
    status: Literal["ok", "rejected"]
    text: str | None = None
    reason: str | None = None
