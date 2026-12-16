from typing import cast, get_args

from langchain.messages import AnyMessage
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.message import add_messages

from app.agents.concierge.state import ConciergeState


def test_concierge_state_uses_add_messages_reducer() -> None:
    _, reducer = get_args(ConciergeState.__annotations__["messages"])

    assert reducer is add_messages


def test_message_reducer_appends_new_ids_and_replaces_existing_ids() -> None:
    history = [
        HumanMessage(content="我想去日本。", id="user-1"),
        AIMessage(content="你更喜欢自然还是城市？", id="assistant-1"),
    ]

    appended = cast(
        list[AnyMessage],
        add_messages(
            history,
            HumanMessage(content="自然风光。", id="user-2"),
        ),
    )
    replaced = cast(
        list[AnyMessage],
        add_messages(
            history,
            AIMessage(content="那你更倾向几月出发？", id="assistant-1"),
        ),
    )

    assert [message.id for message in appended] == [
        "user-1",
        "assistant-1",
        "user-2",
    ]
    assert [message.id for message in replaced] == [
        "user-1",
        "assistant-1",
    ]
    assert replaced[1].content == "那你更倾向几月出发？"
