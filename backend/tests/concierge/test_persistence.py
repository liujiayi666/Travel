import uuid

import pytest
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.concierge.persistence import (
    create_concierge_persistence,
    normalize_postgres_dsn,
)
from app.core.config import settings
from app.memory import (
    TravelFacts,
    load_travel_profile,
    save_travel_facts,
)
from tests.concierge.support import build_test_concierge_graph as build_concierge_graph
from tests.concierge.test_graph import RecordingChatModel, make_context


def test_normalize_postgres_dsn_removes_sqlalchemy_driver() -> None:
    assert (
        normalize_postgres_dsn("postgresql+psycopg_async://travel:travel@localhost:5432/travel")
        == "postgresql://travel:travel@localhost:5432/travel"
    )


@pytest.mark.anyio
async def test_postgres_checkpointer_restores_history_after_reconnect() -> None:
    config: RunnableConfig = {
        "configurable": {"thread_id": f"concierge-test-{uuid.uuid4()}"},
    }
    first_model = RecordingChatModel()
    context = make_context(first_model)

    async with create_concierge_persistence(settings.database_url) as persistence:
        graph = build_concierge_graph(
            chat_model=first_model,
            checkpointer=persistence.checkpointer,
        )
        await graph.ainvoke(
            {"messages": [HumanMessage(content="我想去日本旅游。")]},
            config=config,
            context=context,
        )

    reconnected_model = RecordingChatModel()
    async with create_concierge_persistence(settings.database_url) as persistence:
        graph = build_concierge_graph(
            chat_model=reconnected_model,
            checkpointer=persistence.checkpointer,
        )
        result = await graph.ainvoke(
            {"messages": [HumanMessage(content="我喜欢自然风光，那九州怎么样？")]},
            config=config,
            context=make_context(reconnected_model),
        )

    assert [message.type for message in result["messages"]] == [
        "human",
        "ai",
        "human",
        "ai",
    ]
    assert [message.type for message in reconnected_model.seen_messages[-1]] == [
        "system",
        "human",
        "ai",
        "human",
    ]


@pytest.mark.anyio
async def test_postgres_store_keeps_user_memory_after_reconnect() -> None:
    user_id = uuid.uuid4()

    async with create_concierge_persistence(settings.database_url) as persistence:
        await save_travel_facts(
            persistence.store,
            user_id=user_id,
            facts=TravelFacts(travelers=3),
        )

    async with create_concierge_persistence(settings.database_url) as persistence:
        profile = await load_travel_profile(
            persistence.store,
            user_id=user_id,
        )

    assert profile.facts.travelers == 3
