from typing import Any

import pytest
from pydantic import SecretStr

import app.llm_langchain.factory as factory_module
from app.core.config import Settings
from app.llm_langchain.factory import structured_output_config


@pytest.mark.anyio
@pytest.mark.parametrize(
    (
        "provider",
        "key_field",
        "model_field",
        "base_url_field",
        "expected_model",
        "expected_base_url",
    ),
    [
        (
            "deepseek",
            "deepseek_api_key",
            "deepseek_model",
            "deepseek_base_url",
            "deepseek-test",
            "https://deepseek.example/v1",
        ),
        (
            "glm",
            "glm_api_key",
            "glm_model",
            "glm_base_url",
            "glm-test",
            "https://glm.example/v1",
        ),
    ],
)
async def test_create_chat_runtime_uses_supported_provider_configuration(
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    key_field: str,
    model_field: str,
    base_url_field: str,
    expected_model: str,
    expected_base_url: str,
) -> None:
    captured: dict[str, Any] = {}
    model = object()

    def fake_chat_openai(**kwargs):
        captured.update(kwargs)
        return model

    monkeypatch.setattr(factory_module, "ChatOpenAI", fake_chat_openai)

    settings = Settings.model_validate(
        {
            "llm_provider": provider,
            key_field: SecretStr(f"  {provider}-secret  "),
            model_field: expected_model,
            base_url_field: expected_base_url,
            "llm_timeout": 12.5,
        }
    )

    runtime = await factory_module.create_chat_runtime(settings)

    assert runtime is not None
    assert runtime.provider == provider
    assert runtime.model is model
    assert runtime.max_output_tokens == (
        settings.deepseek_max_token if provider == "deepseek" else settings.glm_max_token
    )
    assert captured["model"] == expected_model
    assert captured["base_url"] == expected_base_url
    assert captured["timeout"] == 12.5
    assert captured["stream_chunk_timeout"] == 12.5
    assert captured["max_retries"] == 0
    assert captured["use_responses_api"] is True
    assert captured["output_version"] == "responses/v1"
    assert captured["store"] is False
    assert captured["stream_usage"] is True
    assert captured["http_socket_options"] == ()
    assert captured["api_key"].get_secret_value() == f"{provider}-secret"
    assert "max_tokens" not in captured

    await runtime.aclose()
    assert runtime.http_async_client.is_closed


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("provider", "key_field"),
    [
        ("deepseek", "deepseek_api_key"),
        ("glm", "glm_api_key"),
    ],
)
@pytest.mark.parametrize(
    "api_key",
    [None, SecretStr("   ")],
    ids=["missing", "blank"],
)
async def test_create_chat_runtime_returns_none_without_usable_key(
    provider: str,
    key_field: str,
    api_key: SecretStr | None,
) -> None:
    settings = Settings.model_validate(
        {
            "llm_provider": provider,
            key_field: api_key,
        }
    )

    assert await factory_module.create_chat_runtime(settings) is None


def test_structured_output_config_matches_provider_capabilities() -> None:
    deepseek = structured_output_config("deepseek")
    glm = structured_output_config("glm")

    assert deepseek.method == "json_schema"
    assert deepseek.strict is None
    assert glm.method == "function_calling"
    assert glm.strict is False


@pytest.mark.anyio
async def test_create_chat_runtime_closes_client_when_model_creation_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clients: list[Any] = []

    class FakeAsyncClient:
        def __init__(self, **kwargs) -> None:
            self.kwargs = kwargs
            self.is_closed = False
            clients.append(self)

        async def aclose(self) -> None:
            self.is_closed = True

    def fail_chat_openai(**kwargs):
        raise RuntimeError("model setup failed")

    monkeypatch.setattr(factory_module.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(factory_module, "ChatOpenAI", fail_chat_openai)

    with pytest.raises(RuntimeError, match="model setup failed"):
        await factory_module.create_chat_runtime(
            Settings(
                llm_provider="deepseek",
                deepseek_api_key=SecretStr("test-secret"),
                llm_timeout=12.5,
            )
        )

    assert len(clients) == 1
    assert clients[0].is_closed is True
