import uuid

import pytest
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from app.concierge.graph import build_concierge_graph
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel, make_context


def preference_namespace(user_id: uuid.UUID) -> tuple[str, ...]:
    return ("users", str(user_id), "travel_preferences")


@pytest.mark.anyio
async def test_graph_injects_saved_user_preference() -> None:
    store = InMemoryStore()
    await store.aput(
        preference_namespace(DEFAULT_USER_ID),
        "travel_preference",
        {"value": "喜欢自然风光，不喜欢安排得太赶。"},
    )
    model = RecordingChatModel()
    graph = build_concierge_graph(store=store)

    await graph.ainvoke(
        {"messages": [HumanMessage(content="推荐一个日本目的地。")]},
        context=make_context(model),
    )

    model_input = model.seen_messages[-1]
    assert [message.type for message in model_input] == ["system", "human", "human"]
    memory_message = str(model_input[1].content)
    assert "自然风光" in memory_message
    assert "不喜欢安排得太赶" in memory_message


@pytest.mark.anyio
async def test_same_user_memory_is_shared_across_threads() -> None:
    store = InMemoryStore()
    await store.aput(
        preference_namespace(DEFAULT_USER_ID),
        "travel_preference",
        {"value": "更倾向公共交通。"},
    )
    model = RecordingChatModel()
    graph = build_concierge_graph(
        checkpointer=InMemorySaver(),
        store=store,
    )
    context = make_context(model)
    first_config: RunnableConfig = {"configurable": {"thread_id": "thread-a"}}
    second_config: RunnableConfig = {"configurable": {"thread_id": "thread-b"}}

    await graph.ainvoke(
        {"messages": [HumanMessage(content="推荐一个日本目的地。")]},
        config=first_config,
        context=context,
    )
    await graph.ainvoke(
        {"messages": [HumanMessage(content="那九州怎么玩？")]},
        config=second_config,
        context=context,
    )

    assert all("公共交通" in str(call[1].content) for call in model.seen_messages)


@pytest.mark.anyio
async def test_memory_is_isolated_between_users() -> None:
    other_user_id = uuid.uuid4()
    store = InMemoryStore()
    await store.aput(
        preference_namespace(other_user_id),
        "travel_preference",
        {"value": "喜欢城市文化。"},
    )
    model = RecordingChatModel()
    graph = build_concierge_graph(store=store)

    await graph.ainvoke(
        {"messages": [HumanMessage(content="推荐一个日本目的地。")]},
        context=make_context(model),
    )

    model_input = model.seen_messages[-1]
    assert [message.type for message in model_input] == ["system", "human"]
    assert "城市文化" not in str(model_input[0].content)


@pytest.mark.anyio
async def test_malformed_memory_is_ignored() -> None:
    store = InMemoryStore()
    await store.aput(
        preference_namespace(DEFAULT_USER_ID),
        "travel_preference",
        {"unexpected": "这不是有效的偏好字段。"},
    )
    model = RecordingChatModel()
    graph = build_concierge_graph(store=store)

    await graph.ainvoke(
        {"messages": [HumanMessage(content="推荐一个日本目的地。")]},
        context=make_context(model),
    )

    assert [message.type for message in model.seen_messages[-1]] == ["system", "human"]


@pytest.mark.anyio
async def test_store_updates_and_deletes_a_memory() -> None:
    store = InMemoryStore()
    namespace = preference_namespace(DEFAULT_USER_ID)

    await store.aput(namespace, "travel_preference", {"value": "喜欢自然风光。"})
    await store.aput(namespace, "travel_preference", {"value": "更喜欢城市文化。"})
    updated = await store.aget(namespace, "travel_preference")

    assert updated is not None
    assert updated.value["value"] == "更喜欢城市文化。"

    await store.adelete(namespace, "travel_preference")

    assert await store.aget(namespace, "travel_preference") is None
