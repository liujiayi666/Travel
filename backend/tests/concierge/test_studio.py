import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from langchain_core.messages import HumanMessage

from app.concierge import studio
from app.llm_langchain.errors import LangChainNotConfiguredError


@pytest.mark.anyio
async def test_studio_graph_builds_concierge_context_and_closes_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat_model = SimpleNamespace()
    chat_runtime = SimpleNamespace(
        provider="deepseek",
        model=chat_model,
        aclose=AsyncMock(),
    )
    graph_result = {
        "messages": [
            HumanMessage(content="推荐九州"),
        ]
    }
    production_graph = SimpleNamespace(
        ainvoke=AsyncMock(return_value=graph_result),
    )

    async def fake_create_chat_runtime() -> SimpleNamespace:
        return chat_runtime

    monkeypatch.setattr(studio, "create_chat_runtime", fake_create_chat_runtime)
    monkeypatch.setattr(studio, "studio_concierge_graph", production_graph)

    result = await studio.studio_concierge_runner.ainvoke(
        {
            "messages": [
                HumanMessage(content="推荐九州"),
            ]
        }
    )

    assert result["messages"] == graph_result["messages"]
    context = production_graph.ainvoke.await_args.kwargs["context"]
    assert context.chat_model is chat_model
    assert context.user_id == uuid.UUID(int=0)
    assert context.memory_extraction_enabled is True
    assert context.structured_output_method == "json_schema"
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
        await studio.studio_concierge_runner.ainvoke(
            {
                "messages": [
                    HumanMessage(content="推荐九州"),
                ]
            }
        )
