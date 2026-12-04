from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from langgraph.runtime import Runtime

from app.llm.errors import LlmNotConfiguredError
from app.planner import studio


@pytest.mark.anyio
async def test_studio_graph_builds_runtime_context_and_closes_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = SimpleNamespace(close=AsyncMock())
    provider = SimpleNamespace(model="test-model")
    analyze = AsyncMock(
        return_value={
            "user_message": "里斯本五天",
            "request_draft": "draft",
        }
    )
    monkeypatch.setattr(
        studio,
        "create_llm_runtime",
        lambda: SimpleNamespace(provider=provider, client=client),
    )
    monkeypatch.setattr(studio, "analyze_requirements", analyze)

    result = await studio.studio_travel_planner_graph.ainvoke({"user_message": "里斯本五天"})

    assert result["request_draft"] == "draft"
    runtime = analyze.await_args.args[1]
    assert isinstance(runtime, Runtime)
    context = runtime.context
    assert context.provider is provider
    assert context.timezone == "Asia/Shanghai"
    assert context.current_time.tzinfo is not None
    client.close.assert_awaited_once()


@pytest.mark.anyio
async def test_studio_graph_fails_clearly_without_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(studio, "create_llm_runtime", lambda: None)

    with pytest.raises(
        LlmNotConfiguredError,
        match="no API key",
    ):
        await studio.studio_travel_planner_graph.ainvoke({"user_message": "里斯本五天"})
