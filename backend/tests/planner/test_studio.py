from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agents.planner import studio
from app.llm_langchain.errors import LangChainNotConfiguredError


@pytest.mark.anyio
async def test_studio_graph_builds_runtime_context_and_closes_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat_model = SimpleNamespace(with_structured_output=lambda *args, **kwargs: None)
    chat_runtime = SimpleNamespace(
        provider="deepseek",
        model=chat_model,
        max_output_tokens=8192,
        aclose=AsyncMock(),
    )
    production_graph = SimpleNamespace(
        ainvoke=AsyncMock(
            return_value={
                "user_message": "里斯本五天",
                "request_draft": "draft",
            }
        )
    )

    async def fake_create_chat_runtime() -> SimpleNamespace:
        return chat_runtime

    monkeypatch.setattr(studio, "create_chat_runtime", fake_create_chat_runtime)
    monkeypatch.setattr(studio, "travel_planner_graph", production_graph)

    result = await studio.studio_travel_planner_runner.ainvoke({"user_message": "里斯本五天"})

    assert result["request_draft"] == "draft"
    context = production_graph.ainvoke.await_args.kwargs["context"]
    assert context.chat_model is chat_model
    assert context.langchain_provider == "deepseek"
    assert context.timezone == "Asia/Shanghai"
    assert context.current_time.tzinfo is not None
    assert context.planner_settings is studio.planner_settings
    chat_runtime.aclose.assert_awaited_once()


@pytest.mark.anyio
async def test_studio_graph_fails_clearly_without_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_create_chat_runtime() -> None:
        return None

    monkeypatch.setattr(studio, "create_chat_runtime", fake_create_chat_runtime)

    with pytest.raises(
        LangChainNotConfiguredError,
        match="no API key",
    ):
        await studio.studio_travel_planner_runner.ainvoke({"user_message": "里斯本五天"})
