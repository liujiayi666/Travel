from types import SimpleNamespace

import pytest
from pydantic import SecretStr

import app.llm.dependencies as llm_dependencies
from app.core.config import Settings, settings


@pytest.mark.parametrize(
    (
        "provider_name",
        "key_field",
        "base_url_field",
        "model_field",
        "max_token_field",
        "expected_base_url",
        "expected_model",
        "expected_max_tokens",
    ),
    [
        (
            "deepseek",
            "deepseek_api_key",
            "deepseek_base_url",
            "deepseek_model",
            "deepseek_max_token",
            "https://deepseek.example/v1",
            "deepseek-test-model",
            321,
        ),
        (
            "glm",
            "glm_api_key",
            "glm_base_url",
            "glm_model",
            "glm_max_token",
            "https://glm.example/v4",
            "glm-test-model",
            654,
        ),
        (
            "gemini",
            "gemini_api_key",
            "gemini_base_url",
            "gemini_model",
            "gemini_max_token",
            "https://gemini.example/v1beta/openai/",
            "gemini-test-model",
            987,
        ),
    ],
)
def test_create_llm_runtime_uses_selected_provider_config(
    monkeypatch: pytest.MonkeyPatch,
    provider_name: str,
    key_field: str,
    base_url_field: str,
    model_field: str,
    max_token_field: str,
    expected_base_url: str,
    expected_model: str,
    expected_max_tokens: int,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", provider_name)
    monkeypatch.setattr(settings, key_field, SecretStr("test-secret"))
    monkeypatch.setattr(settings, base_url_field, expected_base_url)
    monkeypatch.setattr(settings, model_field, expected_model)
    monkeypatch.setattr(settings, max_token_field, expected_max_tokens)

    captured: dict = {}

    def fake_async_openai(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(llm_dependencies, "AsyncOpenAI", fake_async_openai)

    runtime = llm_dependencies.create_llm_runtime()

    assert runtime is not None
    assert runtime.provider.model == expected_model
    assert runtime.provider.max_tokens == expected_max_tokens
    assert captured["api_key"] == "test-secret"
    assert captured["base_url"] == expected_base_url
    assert captured["timeout"] == settings.llm_timeout
    assert captured["max_retries"] == settings.llm_max_retries


def test_settings_accept_gemini_provider_configuration() -> None:
    gemini_settings = Settings(
        llm_provider="gemini",
        gemini_api_key="test-secret",
        gemini_base_url="https://gemini.example/v1beta/openai/",
        gemini_model="gemini-test-model",
        gemini_max_token=987,
    )

    assert gemini_settings.llm_provider == "gemini"
    assert gemini_settings.gemini_api_key is not None
    assert gemini_settings.gemini_base_url == "https://gemini.example/v1beta/openai/"
    assert gemini_settings.gemini_model == "gemini-test-model"
    assert gemini_settings.gemini_max_token == 987


@pytest.mark.parametrize(
    ("provider_name", "key_field"),
    [
        ("deepseek", "deepseek_api_key"),
        ("glm", "glm_api_key"),
        ("gemini", "gemini_api_key"),
    ],
)
@pytest.mark.parametrize(
    "api_key",
    [None, SecretStr("   ")],
    ids=["missing", "blank"],
)
def test_create_llm_runtime_returns_none_without_api_key(
    monkeypatch: pytest.MonkeyPatch,
    provider_name: str,
    key_field: str,
    api_key: SecretStr | None,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", provider_name)
    monkeypatch.setattr(settings, key_field, api_key)

    assert llm_dependencies.create_llm_runtime() is None
