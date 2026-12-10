import logging
from typing import Any, cast

import pytest
from langsmith import Client
from pydantic import ValidationError
from pydantic.types import SecretStr

from app.core.config import Settings
from app.core.langsmith import LangSmithRuntime, _log_tracing_error, configure_langsmith


class FakeLangSmithClient:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.closed = False
        self.flushed = False

    def flush(self) -> None:
        self.flushed = True

    def close(self) -> None:
        self.closed = True


def test_langsmith_requires_api_key_when_enabled() -> None:
    with pytest.raises(ValidationError, match="LANGSMITH_API_KEY is required"):
        Settings(
            langsmith_tracing=True,
            langsmith_api_key=SecretStr("<YOUR_API_KEY>"),
        )


def test_langsmith_endpoint_normalizes_scheme_and_host() -> None:
    settings = Settings(
        langsmith_endpoint="HTTPS://API.SMITH.LANGCHAIN.COM",
    )

    assert settings.langsmith_endpoint == "https://api.smith.langchain.com"


def test_configure_langsmith_passes_workspace_id_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "app.core.langsmith.Client",
        lambda **kwargs: FakeLangSmithClient(**kwargs),
    )
    monkeypatch.setattr(
        "app.core.langsmith.configure",
        lambda **kwargs: configure_calls.append(kwargs),
    )
    settings = Settings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("lsv2_test_secret"),
        langsmith_workspace_id="workspace-123",
    )

    runtime = configure_langsmith(settings)

    assert isinstance(runtime.client, FakeLangSmithClient)
    assert runtime.client.kwargs["workspace_id"] == "workspace-123"


def test_configure_langsmith_disables_tracing_when_not_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "app.core.langsmith.configure",
        lambda **kwargs: calls.append(kwargs),
    )

    runtime = configure_langsmith(Settings(langsmith_tracing=False))

    assert runtime == LangSmithRuntime(client=None, enabled=False, project=None)
    assert calls == [
        {
            "client": None,
            "enabled": False,
            "project_name": None,
            "tags": None,
            "metadata": None,
        }
    ]


def test_configure_langsmith_configures_project_without_logging_secret(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    configure_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "app.core.langsmith.Client",
        lambda **kwargs: FakeLangSmithClient(**kwargs),
    )
    monkeypatch.setattr(
        "app.core.langsmith.configure",
        lambda **kwargs: configure_calls.append(kwargs),
    )
    settings = Settings(
        app_env="test",
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("lsv2_test_secret"),
        langsmith_project="travel-test",
        langsmith_endpoint="https://smith.example",
        llm_provider="deepseek",
    )
    caplog.set_level(logging.INFO, logger="app.core.langsmith")

    runtime = configure_langsmith(settings)
    client = runtime.client
    assert isinstance(client, FakeLangSmithClient)

    assert runtime.enabled is True
    assert runtime.project == "travel-test"
    assert client.kwargs == {
        "api_url": "https://smith.example",
        "api_key": "lsv2_test_secret",
        "tracing_error_callback": _log_tracing_error,
    }
    assert configure_calls == [
        {
            "client": client,
            "enabled": True,
            "project_name": "travel-test",
            "tags": ["travel-copilot", "planner"],
            "metadata": {"app_env": "test", "provider": "deepseek"},
        }
    ]
    assert "lsv2_test_secret" not in caplog.text


def test_langsmith_ingestion_error_is_logged_without_payload(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="app.core.langsmith")

    _log_tracing_error(RuntimeError("Forbidden"))

    assert "langsmith.ingestion_failed" in caplog.text
    assert vars(caplog.records[-1]).get("error") == "Forbidden"


@pytest.mark.anyio
async def test_langsmith_runtime_flushes_closes_and_resets_global_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = FakeLangSmithClient()
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "app.core.langsmith.configure",
        lambda **kwargs: calls.append(kwargs),
    )
    runtime = LangSmithRuntime(
        client=cast(Client, client),
        enabled=True,
        project="travel-test",
    )

    await runtime.aclose()

    assert client.flushed is True
    assert client.closed is True
    assert calls == [
        {
            "client": None,
            "enabled": False,
            "project_name": None,
            "tags": None,
            "metadata": None,
        }
    ]
