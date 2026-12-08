from types import SimpleNamespace

import pytest
from pydantic import SecretStr

import app.llm.dependencies as llm_dependencies
import app.llm.runtime_config as runtime_config_module
from app.core.config import Settings, settings
from app.llm.runtime_config import resolve_llm_config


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
    assert isinstance(
        runtime.provider,
        (
            llm_dependencies.OpenAICompatibleProvider,
            llm_dependencies.OpenAIResponsesProvider,
        ),
    )
    assert runtime.provider.model == expected_model
    assert runtime.provider.max_tokens == expected_max_tokens
    assert captured["api_key"] == "test-secret"
    assert captured["base_url"] == expected_base_url
    assert captured["timeout"] == settings.llm_timeout
    assert captured["max_retries"] == settings.llm_max_retries


def test_settings_accept_gemini_provider_configuration() -> None:
    gemini_settings = Settings(
        llm_provider="gemini",
        gemini_api_key=SecretStr("test-secret"),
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
    ("provider_name", "credentials", "expected_transport"),
    [
        (
            "deepseek",
            {"deepseek_api_key": "test-secret"},
            "responses",
        ),
        (
            "glm",
            {"glm_api_key": "test-secret"},
            "responses",
        ),
        (
            "gemini",
            {"gemini_api_key": "test-secret"},
            "chat_completions",
        ),
        (
            "openai",
            {"openai_api_key": "test-secret"},
            "responses",
        ),
    ],
)
def test_resolved_provider_transport_mapping(
    provider_name: str,
    credentials: dict[str, str],
    expected_transport: str,
) -> None:
    config = Settings.model_validate(
        {
            "llm_provider": provider_name,
            **credentials,
        }
    )

    resolved = resolve_llm_config(config)

    assert resolved is not None
    assert resolved.transport == expected_transport


def test_glm_default_base_url_points_to_responses_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GLM_BASE_URL", raising=False)
    monkeypatch.delenv("glm_base_url", raising=False)

    assert Settings().glm_base_url == "https://open.bigmodel.cn/api/v1"


def test_create_openai_runtime_uses_responses_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("test-secret"))
    monkeypatch.setattr(settings, "openai_base_url", "https://openai.example/v1")
    monkeypatch.setattr(settings, "openai_model", "test-responses-model")
    monkeypatch.setattr(settings, "openai_max_token", 777)

    captured: dict = {}

    def fake_async_openai(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(llm_dependencies, "AsyncOpenAI", fake_async_openai)

    runtime = llm_dependencies.create_llm_runtime()

    assert runtime is not None
    assert isinstance(runtime.provider, llm_dependencies.OpenAIResponsesProvider)
    assert runtime.provider.model == "test-responses-model"
    assert runtime.provider.max_tokens == 777
    assert captured["base_url"] == "https://openai.example/v1"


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


def test_resolved_llm_config_contains_source_without_secret() -> None:
    config = Settings(
        llm_provider="glm",
        glm_api_key=SecretStr("test-secret"),
        glm_model="glm-test-model",
        glm_max_token=8192,
    )

    resolved = resolve_llm_config(config)

    assert resolved is not None
    assert resolved.provider == "glm"
    assert resolved.model == "glm-test-model"
    assert resolved.max_output_tokens == 8192
    assert "api_key_configured=true" in resolved.describe()
    assert "test-secret" not in resolved.describe()


def test_create_llm_runtime_logs_resolved_config_without_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "glm")
    monkeypatch.setattr(settings, "glm_api_key", SecretStr("test-secret"))
    monkeypatch.setattr(settings, "glm_model", "glm-test-model")
    monkeypatch.setattr(settings, "glm_max_token", 8192)
    monkeypatch.setattr(
        llm_dependencies,
        "AsyncOpenAI",
        lambda **kwargs: SimpleNamespace(),
    )
    logged: list[str] = []

    def capture_info(message: str, *args: object, **kwargs: object) -> None:
        logged.append(message % args)

    monkeypatch.setattr(runtime_config_module.logger, "info", capture_info)

    llm_dependencies.create_llm_runtime()

    output = "\n".join(logged)
    assert "ResolvedLlmConfig:" in output
    assert "service=api" in output
    assert "provider=glm" in output
    assert "model=glm-test-model" in output
    assert "max_output_tokens=8192" in output
    assert "api_key_configured=true" in output
    assert "test-secret" not in output
