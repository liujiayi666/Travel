from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.llm.errors import LlmNotConfiguredError
from app.planner import studio


@pytest.mark.anyio
async def test_studio_graph_builds_runtime_context_and_closes_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = SimpleNamespace(close=AsyncMock())
    provider = SimpleNamespace(
        model="test-model",
        complete=AsyncMock(),
        stream=AsyncMock(),
    )
    production_graph = SimpleNamespace(
        ainvoke=AsyncMock(
            return_value={
                "user_message": "里斯本五天",
                "request_draft": "draft",
            }
        )
    )

    def fake_create_llm_runtime(
        *,
        service: str,
        log_config: bool,
    ) -> SimpleNamespace:
        assert service == "studio"
        assert log_config is False
        return SimpleNamespace(provider=provider, client=client)

    monkeypatch.setattr(studio, "create_llm_runtime", fake_create_llm_runtime)
    monkeypatch.setattr(studio, "travel_planner_graph", production_graph)

    result = await studio.studio_travel_planner_runner.ainvoke({"user_message": "里斯本五天"})

    assert result["request_draft"] == "draft"
    context = production_graph.ainvoke.await_args.kwargs["context"]
    assert context.provider is provider
    assert context.timezone == "Asia/Shanghai"
    assert context.current_time.tzinfo is not None
    assert context.planner_settings is studio.planner_settings
    client.close.assert_awaited_once()


@pytest.mark.anyio
async def test_studio_graph_fails_clearly_without_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_create_llm_runtime(
        *,
        service: str,
        log_config: bool,
    ) -> None:
        assert service == "studio"
        assert log_config is False

    monkeypatch.setattr(studio, "create_llm_runtime", fake_create_llm_runtime)

    with pytest.raises(
        LlmNotConfiguredError,
        match="no API key",
    ):
        await studio.studio_travel_planner_runner.ainvoke({"user_message": "里斯本五天"})
