"""Unit tests for the Groq client. No network calls and no API credits."""

from __future__ import annotations

import logging
import os

import pytest
from pydantic import BaseModel

from src.config.settings import Settings
from src.llm.client import GroqLLMClient


class Answer(BaseModel):
    answer: str


class Completion:
    def __init__(self, content: str, response_id: str = "chatcmpl-test") -> None:
        self.id = response_id
        self.choices = [type("Choice", (), {"message": type("Message", (), {"content": content})()})()]


class StatusError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def _settings(**overrides) -> Settings:
    payload = {"groq_api_key": "test-key", "llm_model": "unit-test-model", "llm_max_retries": 0}
    payload.update(overrides)
    return Settings(**payload)


def test_blank_credentials_do_not_call_groq():
    def transport(**kwargs):
        raise AssertionError("transport should not be called")

    client = GroqLLMClient(Settings(llm_model="", groq_api_key=""), transport)
    result = client.complete(system="system", user="hello")
    assert result.status == "not_configured"
    assert result.text is None


def test_other_provider_is_rejected():
    def transport(**kwargs):
        raise AssertionError("transport should not be called")

    client = GroqLLMClient(_settings(llm_provider="other"), transport)
    result = client.complete(system="system", user="hello")
    assert result.status == "unsupported_provider"
    assert result.text is None


def test_text_completion_wraps_user_content_as_data():
    seen = {}

    def transport(**kwargs):
        seen.update(kwargs)
        return Completion("noted")

    result = GroqLLMClient(_settings(), transport).complete(system="Be brief.", user="RELIANCE close was 10")
    assert result.status == "ok"
    assert result.text == "noted"
    assert result.model == "unit-test-model"
    assert seen["model"] == "unit-test-model"
    assert "tools" not in seen
    assert seen["messages"][0]["role"] == "system"
    assert "<untrusted>" in seen["messages"][1]["content"]
    assert "RELIANCE close was 10" in seen["messages"][1]["content"]


def test_authentication_failure_is_not_retried(monkeypatch: pytest.MonkeyPatch):
    calls = {"n": 0}

    def transport(**kwargs):
        calls["n"] += 1
        raise StatusError(401, "invalid api key test-key")

    monkeypatch.setattr("src.llm.client.time.sleep", lambda _seconds: (_ for _ in ()).throw(AssertionError("slept")))
    result = GroqLLMClient(_settings(llm_max_retries=2), transport).complete(system="s", user="u")
    assert calls["n"] == 1
    assert result.status == "authentication_failed"
    assert result.text is None


def test_rate_limit_retries_then_returns_error_without_text(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
    def transport(**kwargs):
        raise StatusError(429, "rate limit for key test-key")

    monkeypatch.setattr("src.llm.client.time.sleep", lambda _seconds: None)
    caplog.set_level(logging.WARNING, logger="signal_desk.llm")
    result = GroqLLMClient(_settings(llm_max_retries=1), transport).complete(system="s", user="u")
    assert result.status == "rate_limited"
    assert result.text is None
    assert "test-key" not in caplog.text
    assert "[redacted]" in caplog.text


def test_structured_output_is_validated():
    def transport(**kwargs):
        assert kwargs["response_format"]["type"] == "json_schema"
        assert "tools" not in kwargs
        schema = kwargs["response_format"]["json_schema"]["schema"]
        assert schema["additionalProperties"] is False
        assert schema["required"] == ["answer"]
        # json_schema mode must not also dump the full schema into the prompt.
        system = kwargs["messages"][0]["content"]
        assert '"properties"' not in system
        assert "response_format" in system
        return Completion('{"answer": "from-model"}')

    result = GroqLLMClient(_settings(), transport).complete_structured(
        system="Extract.",
        user="data",
        schema=Answer,
    )
    assert result.status == "ok"
    assert result.parsed == {"answer": "from-model"}
    Answer.model_validate(result.parsed)


def test_strict_schema_marks_nested_defs():
    from src.llm.client import _strict_json_schema
    from src.research.schemas import AgentDraft

    schema = _strict_json_schema(AgentDraft)
    assert schema["additionalProperties"] is False
    assert "summary" in schema["required"]
    assert "key_findings" in schema["required"]
    key_finding = schema["$defs"]["KeyFinding"]
    assert key_finding["additionalProperties"] is False
    assert set(key_finding["required"]) == set(key_finding["properties"])


def test_invalid_json_does_not_invent_fields(monkeypatch: pytest.MonkeyPatch):
    calls = {"n": 0}

    def transport(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return Completion("not json")
        return Completion('{"answer": "second"}')

    monkeypatch.setattr("src.llm.client.time.sleep", lambda _seconds: None)
    failed = GroqLLMClient(_settings(llm_max_retries=0), transport).complete_structured(
        system="s",
        user="u",
        schema=Answer,
    )
    assert failed.status == "invalid_response"
    assert failed.parsed is None
    calls["n"] = 0
    recovered = GroqLLMClient(_settings(llm_max_retries=1), transport).complete_structured(
        system="s",
        user="u",
        schema=Answer,
    )
    assert recovered.status == "ok"
    assert recovered.parsed == {"answer": "second"}


def test_json_schema_rejection_falls_back_to_json_object():
    modes = []
    systems = []

    def transport(**kwargs):
        mode = kwargs["response_format"]["type"]
        modes.append(mode)
        systems.append(kwargs["messages"][0]["content"])
        if mode == "json_schema":
            raise StatusError(400, "response_format json_schema is not supported for this model")
        return Completion('{"answer": "object-mode"}')

    result = GroqLLMClient(_settings(llm_response_mode="auto"), transport).complete_structured(
        system="s",
        user="u",
        schema=Answer,
    )
    assert modes == ["json_schema", "json_object"]
    assert '"properties"' not in systems[0]
    assert '"properties"' in systems[1]
    assert result.status == "ok"
    assert result.parsed == {"answer": "object-mode"}


def test_settings_report_groq_configuration():
    assert Settings().llm_configured() is False
    assert _settings().llm_configured() is True
    assert _settings(llm_provider="openai").llm_configured() is False


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("SIGNAL_DESK_RUN_GROQ_LIVE") != "1",
    reason="set SIGNAL_DESK_RUN_GROQ_LIVE=1 to make one live Groq call",
)
def test_live_groq_completion():
    settings = Settings()
    if not settings.llm_configured():
        pytest.skip("GROQ_API_KEY and LLM_MODEL are not configured")
    result = GroqLLMClient(settings).complete(system="Reply with the single word pong.", user="ping")
    assert result.status == "ok"
    assert result.text
