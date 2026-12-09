"""Explain a stored forecast without changing its probability."""

from __future__ import annotations

from src.forecasting.schemas import Forecast, ForecastExplanation
from src.llm.client import GroqLLMClient


def explain_forecast(client: GroqLLMClient, forecast: Forecast) -> ForecastExplanation:
    probability = f"{forecast.probability_outperform:.6f}"
    brier = forecast.validation_metrics.get("test_brier")
    brier_text = f"{float(brier):.6f}" if isinstance(brier, (int, float)) else ""
    result = client.generate_text(
        system=(
            "Explain this numerical forecast in plain language. "
            "Repeat probability_outperform and test_brier exactly as given. "
            "Do not calculate a new probability and do not change either number."
        ),
        user=(
            f"model_name: {forecast.model_name}\n"
            f"probability_outperform: {probability}\n"
            f"test_brier: {brier_text}\n"
            f"calibration_method: {forecast.calibration_method}\n"
            f"data_quality_status: {forecast.data_quality_status}\n"
            "The probability is the model output, not a recommendation."
        ),
    )
    if result.status != "ok" or not result.text:
        return ForecastExplanation(status="rejected", reason=result.status)
    if probability not in result.text or (brier_text and brier_text not in result.text):
        return ForecastExplanation(
            status="rejected",
            reason="explanation_changed_a_model_number",
        )
    return ForecastExplanation(status="ok", text=result.text)
