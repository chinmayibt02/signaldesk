"""Service behaviour the dashboard depends on."""

from pathlib import Path

from src.config.settings import Settings
from src.services.desk import DeskService


def test_missing_groq_configuration_is_visible(tmp_path: Path):
    settings = Settings(
        signal_desk_db_path=tmp_path / "missing.sqlite",
        llm_model="",
        groq_api_key="",
    )
    service = DeskService(settings, tmp_path)
    result = service.start_research("RELIANCE.NS")
    assert result["status"] == "not_configured"
    assert result["report"] is None
    assert "GROQ_API_KEY" in result["detail"]


def test_empty_database_has_no_market_rows_or_evidence(tmp_path: Path):
    settings = Settings(signal_desk_db_path=tmp_path / "missing.sqlite")
    service = DeskService(settings, tmp_path)
    assert service.market_rows() == []
    assert service.search_evidence("revenue", "RELIANCE.NS", None) == []
    assert service.model_label() == "not configured"


def test_a_second_research_call_does_not_start(tmp_path: Path):
    settings = Settings(signal_desk_db_path=tmp_path / "missing.sqlite", groq_api_key="test-key", llm_model="unit-test-model")
    service = DeskService(settings, tmp_path)
    service._running = True
    result = service.start_research("RELIANCE.NS")
    assert result["status"] == "already_running"
    assert result["report"] is None
