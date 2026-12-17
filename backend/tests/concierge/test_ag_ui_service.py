import asyncio
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, Literal, cast

import pytest
from ag_ui.core import (
    EventType,
    MessagesSnapshotEvent,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedCancelledOutcome,
    RunFinishedEvent,
    StepFinishedEvent,
    StepStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    ToolCallArgsEvent,
    ToolCallEndEvent,
    ToolCallResultEvent,
    ToolCallStartEvent,
    UserMessage,
)
from langchain.agents.middleware.model_call_limit import (
    ModelCallLimitExceededError,
)
from langchain.agents.middleware.tool_call_limit import (
    ToolCallLimitExceededError,
)
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Interrupt as LangGraphInterrupt
from sqlalchemy import select

from app.agents.concierge.ag_ui_service import (
    ConciergeGraph,
    _is_user_facing_stream_metadata,
    latest_ag_ui_user_content,
    stream_concierge_ag_ui,
)
from app.agents.concierge.planner_adapter import BudgetDecision, PlannerOutcome
from app.agents.concierge.planning import TurnRouteDecision
from app.agents.concierge.service import prepare_concierge_run
from app.agents.models import AgentRun
from app.agents.planner.models import (
    ItineraryActivity,
    ItineraryDay,
    RequirementGateResult,
    TravelPlan,
    TravelRequest,
)
from app.agents.run_registry import RunControl
from app.conversations.models import Conversation, Message
from app.core.config import settings
from app.llm_langchain.factory import ChatRuntime
from app.tools.registry import CONCIERGE_TOOLS
from tests.concierge.conftest import ConciergeTestDatabase
from tests.concierge.support import (
    FakeConciergeGraph,
)
from tests.concierge.support import (
    build_test_concierge_graph as build_concierge_graph,
)
from tests.concierge.test_function_calling import ScriptedToolCallingChatModel
from tests.concierge.test_graph import RecordingChatModel
from tests.concierge.test_weather_tool import FakeWeatherProvider, make_forecast
from tests.tools.test_places import FakePlacesProvider, make_candidate


def make_input(
    *,
    thread_id: str = "client-thread",
    messages: Sequence[UserMessage] | None = None,
) -> RunAgentInput:
    return RunAgentInput(
        thread_id=thread_id,
        run_id="run-1",
        messages=list(messages or [UserMessage(id="user-1", content="推荐一个日本目的地。")]),
    )


def make_chat_runtime(model) -> ChatRuntime:
    return cast(
        ChatRuntime,
        SimpleNamespace(
            provider="deepseek",
            model=model,
            max_output_tokens=8192,
        ),
    )


class HangingConciergeGraph:
    async def aget_state(self, config: RunnableConfig):
        del config
        return SimpleNamespace(values={})

    async def astream(self, *args, **kwargs):
        del args, kwargs
        while True:
            await asyncio.sleep(0.01)
            yield "messages", (AIMessageChunk(content=""), {})


class MessageSequenceConciergeGraph:
    def __init__(
        self,
        *,
        messages: Sequence[BaseMessage],
        final_message: AIMessage,
    ) -> None:
        self.messages = messages
        self.final_message = final_message

    async def aget_state(self, config: RunnableConfig):
        del config
        return SimpleNamespace(
            values={
                "messages": [
                    HumanMessage(id="user-1", content="推荐一个日本目的地。"),
                    self.final_message,
                ]
            }
        )

    async def astream(self, *args, **kwargs):
        del args
        assert kwargs["stream_mode"] == ["messages", "updates", "custom"]
        for message in self.messages:
            yield "messages", (message, {"langgraph_node": "respond"})

    async def aupdate_state(
        self,
        config: RunnableConfig,
        values: dict[str, Any],
    ) -> None:
        del config, values


def tool_call_stream(
    *,
    result_content: str = '{"total":24000,"currency":"CNY"}',
    result_status: Literal["success", "error"] = "success",
) -> tuple[BaseMessage, ...]:
    return (
        AIMessageChunk(
            id="tool-call-model-run",
            content="",
            tool_call_chunks=[
                {
                    "name": "estimate_trip_budget",
                    "args": "",
                    "id": "call-1",
                    "index": 0,
                    "type": "tool_call_chunk",
                }
            ],
        ),
        AIMessageChunk(
            id="tool-call-model-run",
            content="",
            tool_call_chunks=[
                {
                    "name": None,
                    "args": '{"days":3,',
                    "id": None,
                    "index": 0,
                    "type": "tool_call_chunk",
                }
            ],
        ),
        AIMessageChunk(
            id="tool-call-model-run",
            content="",
            tool_call_chunks=[
                {
                    "name": None,
                    "args": '"travelers":2}',
                    "id": None,
                    "index": 0,
                    "type": "tool_call_chunk",
                }
            ],
        ),
        ToolMessage(
            id="tool-result-1",
            content=result_content,
            tool_call_id="call-1",
            name="estimate_trip_budget",
            status=result_status,
        ),
    )


async def prepare_active(
    database: ConciergeTestDatabase,
    *,
    content: str = "推荐一个日本目的地。",
):
    async with database.session_factory() as session:
        active = await prepare_concierge_run(
            session,
            user_id=database.user_id,
            conversation_id=database.conversation_id,
            content=content,
            provider_name="deepseek",
            model="recording-chat-model",
        )
        return session, active


def test_latest_ag_ui_user_content_uses_latest_trimmed_message() -> None:
    payload = make_input(
        messages=[
            UserMessage(id="user-1", content="旧问题"),
            UserMessage(id="user-2", content="  最新问题  "),
        ]
    )

    assert latest_ag_ui_user_content(payload) == "最新问题"


def test_latest_ag_ui_user_content_rejects_blank_message() -> None:
    payload = make_input(
        messages=[UserMessage(id="user-1", content="   ")],
    )

    with pytest.raises(ValueError, match="must contain text"):
        latest_ag_ui_user_content(payload)


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [
        ({"langgraph_node": "respond"}, True),
        ({"langgraph_node": "present_planner_result"}, True),
        ({"langgraph_node": "extract_memory"}, False),
        ("history", False),
        (None, False),
    ],
)
def test_user_facing_stream_metadata_requires_a_visible_node(
    metadata: object,
    expected: bool,
) -> None:
    assert _is_user_facing_stream_metadata(metadata) is expected


@pytest.mark.anyio
async def test_stream_persists_exchange_completes_run_and_releases_lease(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph()
    model = RecordingChatModel()
    session, active = await prepare_active(concierge_db)
    input_data = make_input(thread_id=str(concierge_db.conversation_id))

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=input_data,
            chat_runtime=make_chat_runtime(model),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message)
                    .where(Message.conversation_id == concierge_db.conversation_id)
                    .order_by(Message.created_at.asc(), Message.id.asc())
                )
            ).all()
        )

    assert [event.type for event in events] == [
        EventType.RUN_STARTED,
        EventType.TEXT_MESSAGE_START,
        EventType.TEXT_MESSAGE_CONTENT,
        EventType.TEXT_MESSAGE_CONTENT,
        EventType.TEXT_MESSAGE_END,
        EventType.MESSAGES_SNAPSHOT,
        EventType.RUN_FINISHED,
    ]
    assert agent_run is not None
    assert agent_run.status == "completed"
    assert agent_run.user_message_id == messages[0].id
    assert agent_run.assistant_message_id == messages[1].id
    assert conversation is not None
    assert conversation.processing_token is None
    assert [message.role for message in messages] == ["user", "assistant"]

    text_start_event = events[1]
    assert isinstance(text_start_event, TextMessageStartEvent)
    assert text_start_event.message_id == str(messages[1].id)

    snapshot_event = events[5]
    assert isinstance(snapshot_event, MessagesSnapshotEvent)
    assert snapshot_event.metadata == {"source": "conversation-service"}
    assert [message.id for message in snapshot_event.messages] == [
        str(messages[0].id),
        str(messages[1].id),
    ]
    assert [message.metadata for message in snapshot_event.messages] == [
        {
            "conversationId": str(concierge_db.conversation_id),
            "createdAt": messages[0].created_at.isoformat(),
            "status": "completed",
        },
        {
            "conversationId": str(concierge_db.conversation_id),
            "createdAt": messages[1].created_at.isoformat(),
            "status": "completed",
        },
    ]


@pytest.mark.anyio
async def test_stream_persists_itinerary_preview_artifact(
    concierge_db: ConciergeTestDatabase,
) -> None:
    plan = TravelPlan(
        title="京都三日",
        summary="以寺庙和老街为主。",
        currency="CNY",
        days=(
            ItineraryDay(
                day_number=1,
                title="东山漫步",
                activities=(
                    ItineraryActivity(
                        title="清水寺",
                        description="从清水舞台俯瞰京都。",
                        location="清水寺",
                        time_of_day="morning",
                    ),
                ),
            ),
        ),
        cost_items=(),
        estimated_total=Decimal(3200),
    )
    request = TravelRequest(
        destination="京都",
        days=1,
        travelers=2,
        budget=Decimal(5000),
        currency="CNY",
        travel_style="balanced",
    )
    requirements = RequirementGateResult(
        request=request,
        assumptions=(),
        warnings=(),
        issues=(),
        clarification_question=None,
        status="request_ready",
    )
    outcome = PlannerOutcome(
        status="completed",
        message="京都行程已生成。",
        plan=plan,
    )
    graph = FakeConciergeGraph(
        chunks=("京都行程已生成。",),
        values={
            "messages": [
                HumanMessage(id="user-1", content="帮我规划京都三天。"),
                AIMessage(id="assistant-1", content=outcome.message),
            ],
            "requirements": requirements,
            "planner_outcome": outcome,
        },
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    snapshot = next(event for event in events if isinstance(event, MessagesSnapshotEvent))
    assistant = snapshot.messages[-1]
    assert assistant.metadata is not None
    artifact = assistant.metadata["artifact"]
    assert artifact["type"] == "itinerary_preview"
    assert artifact["map_status"] == "unavailable"
    assert artifact["days"][0]["stops"][0]["location_label"] == "清水寺"

    async with concierge_db.session_factory() as verify_session:
        stored = await verify_session.get(
            Message,
            uuid.UUID(assistant.id),
        )
    assert stored is not None
    assert stored.artifact == artifact


@pytest.mark.anyio
async def test_stream_hides_internal_structured_output_from_users(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(
        chunks=(
            '{"preferences":null,"facts":null,"history":null}',
            '{"selected_ids":["fact:home_city","fact:travelers"]}',
            '{"route":"plan"}',
            "最终回答。",
        ),
        message_nodes=(
            "extract_memory",
            "retrieve_memory",
            "analyze_turn",
            "respond",
        ),
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    text = "".join(event.delta for event in events if isinstance(event, TextMessageContentEvent))
    assert text == "最终回答。"
    assert sum(isinstance(event, TextMessageStartEvent) for event in events) == 1


@pytest.mark.anyio
async def test_stream_emits_planner_step_progress_events(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(
        updates=(
            {"analyze_turn": {"route": "plan"}},
            {"invoke_planner": {"planner_outcome": {}}},
        ),
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    step_events = [
        event for event in events if isinstance(event, (StepStartedEvent, StepFinishedEvent))
    ]
    assert len(step_events) == 2
    assert isinstance(step_events[0], StepStartedEvent)
    assert step_events[0].step_name == "travel_planning"
    assert step_events[0].metadata == {"label": "Planning your itinerary…"}
    assert isinstance(step_events[1], StepFinishedEvent)
    assert step_events[1].step_name == "travel_planning"
    assert events.index(step_events[0]) < events.index(step_events[1])


@pytest.mark.anyio
async def test_stream_failure_marks_run_failed_without_messages(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(error=RuntimeError("private provider response"))
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message).where(Message.conversation_id == concierge_db.conversation_id)
                )
            ).all()
        )

    assert agent_run is not None
    assert agent_run.status == "failed"
    assert conversation is not None
    assert conversation.processing_token is None
    assert messages == []

    error_event = events[-1]
    assert isinstance(error_event, RunErrorEvent)
    assert error_event.code == "concierge_run_failed"
    assert "private provider response" not in error_event.message


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("error", "expected_failure_code"),
    [
        (
            ModelCallLimitExceededError(
                thread_count=2,
                run_count=2,
                thread_limit=None,
                run_limit=2,
            ),
            "agent_model_call_limit",
        ),
        (
            ToolCallLimitExceededError(
                thread_count=2,
                run_count=2,
                thread_limit=None,
                run_limit=2,
            ),
            "agent_tool_call_limit",
        ),
    ],
)
async def test_stream_limit_failure_marks_run_failed_without_messages(
    concierge_db: ConciergeTestDatabase,
    error: Exception,
    expected_failure_code: str,
) -> None:
    graph = FakeConciergeGraph(error=error)
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message).where(Message.conversation_id == concierge_db.conversation_id)
                )
            ).all()
        )

    assert agent_run is not None
    assert agent_run.status == "failed"
    assert agent_run.failure_code == expected_failure_code
    assert conversation is not None
    assert conversation.processing_token is None
    assert messages == []

    error_event = events[-1]
    assert isinstance(error_event, RunErrorEvent)
    assert error_event.code == "concierge_run_failed"
    assert error_event.message == "The concierge could not complete this request."


@pytest.mark.anyio
async def test_stream_cancellation_marks_run_cancelled_and_releases_lease(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(error=asyncio.CancelledError())
    session, active = await prepare_active(concierge_db)
    events = []

    with pytest.raises(asyncio.CancelledError):
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        ):
            events.append(event)
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message).where(Message.conversation_id == concierge_db.conversation_id)
                )
            ).all()
        )

    assert [event.type for event in events] == [EventType.RUN_STARTED]
    assert agent_run is not None
    assert agent_run.status == "cancelled"
    assert conversation is not None
    assert conversation.processing_token is None
    assert messages == []


@pytest.mark.anyio
@pytest.mark.parametrize("partial", ["先去西湖。", None])
async def test_user_stop_persists_partial_exchange_and_emits_cancelled_outcome(
    concierge_db: ConciergeTestDatabase,
    partial: str | None,
) -> None:
    class BlockingConciergeGraph:
        def __init__(self) -> None:
            self.stream_ready = asyncio.Event()

        async def astream(self, *args: Any, **kwargs: Any):
            del args, kwargs
            if partial is not None:
                yield (
                    "messages",
                    (
                        AIMessageChunk(content=partial),
                        {"langgraph_node": "respond"},
                    ),
                )
            self.stream_ready.set()
            await asyncio.Event().wait()

        async def aget_state(self, config: RunnableConfig):
            del config
            return SimpleNamespace(values={})

    graph = BlockingConciergeGraph()
    session, active = await prepare_active(concierge_db)
    control = RunControl(
        agent_run_id=str(active.agent_run.id),
        conversation_id=str(concierge_db.conversation_id),
        user_id=str(concierge_db.user_id),
    )

    async def collect_events():
        return [
            event
            async for event in stream_concierge_ag_ui(
                session,
                cast(ConciergeGraph, graph),
                conversation_id=concierge_db.conversation_id,
                user_id=concierge_db.user_id,
                input_data=make_input(thread_id=str(concierge_db.conversation_id)),
                chat_runtime=make_chat_runtime(RecordingChatModel()),
                concierge_prepared_run=active,
                run_control=control,
            )
        ]

    consumer = asyncio.create_task(collect_events())
    await asyncio.wait_for(graph.stream_ready.wait(), timeout=2)
    assert control.request_cancel() is True
    events = await asyncio.wait_for(consumer, timeout=5)
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message)
                    .where(Message.conversation_id == concierge_db.conversation_id)
                    .order_by(Message.created_at.asc(), Message.id.asc())
                )
            ).all()
        )

    assert agent_run is not None
    assert agent_run.status == "cancelled"
    assert agent_run.user_message_id == messages[0].id
    assert agent_run.assistant_message_id == (messages[1].id if partial is not None else None)
    assert conversation is not None
    assert conversation.processing_token is None
    expected_messages = [
        ("user", "推荐一个日本目的地。", "completed"),
    ]
    if partial is not None:
        expected_messages.append(("assistant", partial, "cancelled"))
    assert [(message.role, message.content, message.status) for message in messages] == (
        expected_messages
    )
    assert isinstance(events[-1], RunFinishedEvent)
    assert isinstance(events[-1].outcome, RunFinishedCancelledOutcome)
    snapshot = next(event for event in events if isinstance(event, MessagesSnapshotEvent))
    expected_statuses = ["completed"] + (["cancelled"] if partial is not None else [])
    assert [
        message.metadata["status"] if message.metadata is not None else None
        for message in snapshot.messages
    ] == expected_statuses


@pytest.mark.anyio
async def test_stream_falls_back_to_final_message_once(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(chunks=())
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    assert sum(isinstance(event, TextMessageStartEvent) for event in events) == 1
    assert sum(isinstance(event, TextMessageEndEvent) for event in events) == 1
    content_events = [event for event in events if isinstance(event, TextMessageContentEvent)]
    assert len(content_events) > 1
    assert "".join(event.delta for event in content_events) == "推荐九州，适合自然风光。"


@pytest.mark.anyio
async def test_real_graph_streams_through_ag_ui(
    concierge_db: ConciergeTestDatabase,
) -> None:
    class ToolBindableGenericFakeChatModel(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs: Any) -> Any:
            del tools, kwargs
            return self

        def with_structured_output(
            self,
            schema,
            **kwargs: Any,
        ) -> Any:
            del kwargs
            if schema is not TurnRouteDecision:
                raise NotImplementedError(f"Unsupported schema {schema!r}")

            async def invoke(
                messages: list[BaseMessage],
                **invoke_kwargs: Any,
            ) -> dict[str, Any]:
                del messages, invoke_kwargs
                return {
                    "raw": AIMessage(content=""),
                    "parsed": TurnRouteDecision(route="respond"),
                    "parsing_error": None,
                }

            return RunnableLambda(invoke)

    model = ToolBindableGenericFakeChatModel(
        messages=iter([AIMessage(content="推荐 九州。")]),
    )
    graph = build_concierge_graph(
        chat_model=model,
        tools=(),
        checkpointer=InMemorySaver(),
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            graph,
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(model),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    content_events = [event for event in events if isinstance(event, TextMessageContentEvent)]
    text = "".join(event.delta for event in content_events)
    assert len(content_events) > 1
    assert text == "推荐 九州。"


@pytest.mark.anyio
async def test_real_graph_executes_weather_tool_through_ag_ui(
    concierge_db: ConciergeTestDatabase,
) -> None:
    provider = FakeWeatherProvider(make_forecast())
    model = ScriptedToolCallingChatModel(
        tool_name="get_weather_forecast",
        tool_args={
            "destination": "福冈",
            "start_date": "2026-12-20",
            "end_date": "2026-12-20",
        },
        final_text="福冈 12 月 20 日约 6 到 13°C，降水概率 20%。",
    )
    graph = build_concierge_graph(
        chat_model=model,
        tools=CONCIERGE_TOOLS,
        checkpointer=InMemorySaver(),
    )
    session, active = await prepare_active(
        concierge_db,
        content="福冈 12 月 20 日天气怎么样？",
    )

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            graph,
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(
                thread_id=str(concierge_db.conversation_id),
                messages=[
                    UserMessage(
                        id="user-weather",
                        content="福冈 12 月 20 日天气怎么样？",
                    )
                ],
            ),
            chat_runtime=make_chat_runtime(model),
            concierge_prepared_run=active,
            weather_provider=provider,
        )
    ]
    await session.close()

    event_types = [event.type for event in events]
    assert event_types[:6] == [
        EventType.RUN_STARTED,
        EventType.TOOL_CALL_START,
        EventType.TOOL_CALL_ARGS,
        EventType.TOOL_CALL_END,
        EventType.TOOL_CALL_RESULT,
        EventType.TEXT_MESSAGE_START,
    ]
    assert event_types[-3:] == [
        EventType.TEXT_MESSAGE_END,
        EventType.MESSAGES_SNAPSHOT,
        EventType.RUN_FINISHED,
    ]
    assert all(event_type == EventType.TEXT_MESSAGE_CONTENT for event_type in event_types[6:-3])
    assert len(provider.queries) == 1
    assert provider.queries[0].destination == "福冈"

    tool_result = events[4]
    assert isinstance(tool_result, ToolCallResultEvent)
    assert tool_result.metadata == {"status": "success"}

    text = "".join(event.delta for event in events if isinstance(event, TextMessageContentEvent))
    assert text == "福冈 12 月 20 日约 6 到 13°C，降水概率 20%。"


@pytest.mark.anyio
async def test_real_graph_executes_places_tool_through_ag_ui(
    concierge_db: ConciergeTestDatabase,
) -> None:
    provider = FakePlacesProvider((make_candidate(),))
    model = ScriptedToolCallingChatModel(
        tool_name="search_places",
        tool_args={"query": "福冈"},
        final_text="我找到了日本福冈市。",
    )
    graph = build_concierge_graph(
        chat_model=model,
        tools=CONCIERGE_TOOLS,
        checkpointer=InMemorySaver(),
    )
    session, active = await prepare_active(
        concierge_db,
        content="帮我确认福冈在哪里。",
    )

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            graph,
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(
                thread_id=str(concierge_db.conversation_id),
                messages=[
                    UserMessage(
                        id="user-places",
                        content="帮我确认福冈在哪里。",
                    )
                ],
            ),
            chat_runtime=make_chat_runtime(model),
            concierge_prepared_run=active,
            places_provider=provider,
        )
    ]
    await session.close()

    event_types = [event.type for event in events]
    assert event_types[:6] == [
        EventType.RUN_STARTED,
        EventType.TOOL_CALL_START,
        EventType.TOOL_CALL_ARGS,
        EventType.TOOL_CALL_END,
        EventType.TOOL_CALL_RESULT,
        EventType.TEXT_MESSAGE_START,
    ]
    assert event_types[-3:] == [
        EventType.TEXT_MESSAGE_END,
        EventType.MESSAGES_SNAPSHOT,
        EventType.RUN_FINISHED,
    ]
    assert all(event_type == EventType.TEXT_MESSAGE_CONTENT for event_type in event_types[6:-3])
    assert len(provider.queries) == 1
    assert provider.queries[0].query == "福冈"

    text = "".join(event.delta for event in events if isinstance(event, TextMessageContentEvent))
    assert text == "我找到了日本福冈市。"


@pytest.mark.anyio
async def test_stream_emits_ag_ui_tool_call_lifecycle(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = MessageSequenceConciergeGraph(
        messages=(
            *tool_call_stream(),
            AIMessageChunk(
                id="answer-model-run",
                content="按你的预算，九州三天大约两万四千元。",
            ),
        ),
        final_message=AIMessage(
            id="assistant-answer",
            content="按你的预算，九州三天大约两万四千元。",
        ),
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    assert [event.type for event in events] == [
        EventType.RUN_STARTED,
        EventType.TOOL_CALL_START,
        EventType.TOOL_CALL_ARGS,
        EventType.TOOL_CALL_ARGS,
        EventType.TOOL_CALL_END,
        EventType.TOOL_CALL_RESULT,
        EventType.TEXT_MESSAGE_START,
        EventType.TEXT_MESSAGE_CONTENT,
        EventType.TEXT_MESSAGE_END,
        EventType.MESSAGES_SNAPSHOT,
        EventType.RUN_FINISHED,
    ]

    tool_start = events[1]
    assert isinstance(tool_start, ToolCallStartEvent)
    assert tool_start.tool_call_id == "call-1"
    assert tool_start.tool_call_name == "estimate_trip_budget"

    args_events = [event for event in events if isinstance(event, ToolCallArgsEvent)]
    assert "".join(event.delta for event in args_events) == ('{"days":3,"travelers":2}')

    tool_end = events[4]
    assert isinstance(tool_end, ToolCallEndEvent)
    assert tool_end.tool_call_id == "call-1"

    tool_result = events[5]
    assert isinstance(tool_result, ToolCallResultEvent)
    assert tool_result.message_id == "tool-result-1"
    assert tool_result.tool_call_id == "call-1"
    assert tool_result.content == '{"total":24000,"currency":"CNY"}'
    assert tool_result.metadata == {"status": "success"}

    text = "".join(event.delta for event in events if isinstance(event, TextMessageContentEvent))
    assert text == "按你的预算，九州三天大约两万四千元。"


@pytest.mark.anyio
async def test_stream_emits_safe_tool_error_and_keeps_final_answer(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = MessageSequenceConciergeGraph(
        messages=(
            *tool_call_stream(
                result_content="upstream secret error",
                result_status="error",
            ),
            AIMessageChunk(
                id="answer-model-run",
                content="预算工具暂时不可用，我可以先按你的行程天数给估算范围。",
            ),
        ),
        final_message=AIMessage(
            id="assistant-answer",
            content="预算工具暂时不可用，我可以先按你的行程天数给估算范围。",
        ),
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    tool_result = next(event for event in events if isinstance(event, ToolCallResultEvent))
    assert tool_result.content == "Tool execution failed."
    assert tool_result.metadata == {"status": "error"}
    assert "upstream secret error" not in str(tool_result)
    assert events[-1].type == EventType.RUN_FINISHED
    assert any(isinstance(event, TextMessageContentEvent) for event in events)


@pytest.mark.anyio
async def test_stream_emits_tool_events_for_non_streaming_tool_call(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = MessageSequenceConciergeGraph(
        messages=(
            AIMessage(
                id="tool-call-model-run",
                content="",
                tool_calls=[
                    {
                        "id": "call-2",
                        "name": "estimate_trip_budget",
                        "args": {
                            "days": 3,
                            "travelers": 2,
                            "daily_budget_per_person": 4000,
                        },
                        "type": "tool_call",
                    }
                ],
            ),
            ToolMessage(
                id="tool-result-2",
                content="预算已计算。",
                tool_call_id="call-2",
                name="estimate_trip_budget",
            ),
            AIMessageChunk(id="answer-model-run", content="三天预算约两万四千元。"),
        ),
        final_message=AIMessage(
            id="assistant-answer",
            content="三天预算约两万四千元。",
        ),
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    tool_start = next(event for event in events if isinstance(event, ToolCallStartEvent))
    tool_args = next(event for event in events if isinstance(event, ToolCallArgsEvent))
    assert tool_start.tool_call_id == "call-2"
    assert tool_args.tool_call_id == "call-2"
    assert tool_args.delta == ('{"days":3,"travelers":2,"daily_budget_per_person":4000}')
    assert any(isinstance(event, ToolCallEndEvent) for event in events)
    assert any(isinstance(event, ToolCallResultEvent) for event in events)


@pytest.mark.anyio
async def test_stale_checkpoint_is_rebuilt_from_database_before_run(
    concierge_db: ConciergeTestDatabase,
) -> None:
    old_user_id = uuid.uuid4()
    old_assistant_id = uuid.uuid4()
    created_at = datetime.now(UTC)

    async with concierge_db.session_factory() as session:
        session.add_all(
            [
                Message(
                    id=old_user_id,
                    conversation_id=concierge_db.conversation_id,
                    role="user",
                    content="我上次说过喜欢自然风光。",
                    created_at=created_at,
                ),
                Message(
                    id=old_assistant_id,
                    conversation_id=concierge_db.conversation_id,
                    role="assistant",
                    content="记住了，你更喜欢自然风光。",
                    created_at=created_at + timedelta(microseconds=1),
                ),
            ]
        )
        await session.commit()

    model = RecordingChatModel()
    graph = build_concierge_graph(
        chat_model=model,
        checkpointer=InMemorySaver(),
    )
    config: RunnableConfig = {
        "configurable": {
            "thread_id": f"concierge:{concierge_db.conversation_id}",
        }
    }
    await graph.aupdate_state(
        config,
        {
            "messages": [
                HumanMessage(id="stale-user", content="这是错误的旧上下文。"),
            ],
            "last_persisted_message_id": "stale-user",
        },
    )

    session, active = await prepare_active(concierge_db)
    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            graph,
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(model),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    checkpoint = await graph.aget_state(config)
    checkpoint_values = checkpoint.values or {}
    checkpoint_messages = checkpoint_values["messages"]

    async with concierge_db.session_factory() as verify_session:
        db_messages = list(
            (
                await verify_session.scalars(
                    select(Message)
                    .where(Message.conversation_id == concierge_db.conversation_id)
                    .order_by(Message.created_at.asc(), Message.id.asc())
                )
            ).all()
        )

    assert [message.id for message in checkpoint_messages] == [
        str(message.id) for message in db_messages
    ]
    assert checkpoint_values["last_persisted_message_id"] == str(db_messages[-1].id)
    assert "这是错误的旧上下文。" not in str(
        [message.content for message in model.seen_messages[-1]]
    )
    assert any(
        "我上次说过喜欢自然风光。" in str(message.content) for message in model.seen_messages[-1]
    )
    assert events[-1].type == EventType.RUN_FINISHED


@pytest.mark.anyio
async def test_checkpoint_read_failure_fails_run_and_releases_lease(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(
        state_error=RuntimeError("checkpoint unavailable"),
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)

    assert [event.type for event in events] == [
        EventType.RUN_STARTED,
        EventType.RUN_ERROR,
    ]
    assert agent_run is not None
    assert agent_run.status == "failed"
    assert conversation is not None
    assert conversation.processing_token is None


@pytest.mark.anyio
async def test_snapshot_failure_after_commit_keeps_run_successful(
    concierge_db: ConciergeTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    graph = FakeConciergeGraph()
    session, active = await prepare_active(concierge_db)

    async def fail_snapshot(*args, **kwargs):
        del args, kwargs
        raise RuntimeError("snapshot query failed")

    monkeypatch.setattr(
        "app.agents.concierge.ag_ui_service._load_db_snapshot_messages",
        fail_snapshot,
    )

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message).where(Message.conversation_id == concierge_db.conversation_id)
                )
            ).all()
        )

    assert events[-1].type == EventType.RUN_FINISHED
    assert all(event.type != EventType.RUN_ERROR for event in events)
    assert all(event.type != EventType.MESSAGES_SNAPSHOT for event in events)
    assert agent_run is not None
    assert agent_run.status == "completed"
    assert conversation is not None
    assert conversation.processing_token is None
    assert [message.role for message in messages] == ["user", "assistant"]


@pytest.mark.anyio
async def test_concierge_timeout_marks_run_failed_and_releases_lease(
    concierge_db: ConciergeTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, active = await prepare_active(
        concierge_db,
        content="这条请求会一直挂起。",
    )
    monkeypatch.setattr(settings, "agent_run_timeout", 0.05)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, HangingConciergeGraph()),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)

    assert [event.type for event in events] == [
        EventType.RUN_STARTED,
        EventType.RUN_ERROR,
    ]
    error_event = events[-1]
    assert isinstance(error_event, RunErrorEvent)
    assert error_event.code == "concierge_timeout"
    assert agent_run is not None
    assert agent_run.status == "failed"
    assert agent_run.failure_code == "agent_timeout"
    assert conversation is not None
    assert conversation.processing_token is None


class InterruptingConciergeGraph:
    def __init__(self, interrupt: LangGraphInterrupt) -> None:
        self.interrupt = interrupt

    async def aget_state(self, config: RunnableConfig):
        del config
        return SimpleNamespace(
            values={
                "messages": [
                    HumanMessage(
                        id="user-1",
                        content="帮我规划成都三天，预算五千。",
                    ),
                ]
            },
            interrupts=(self.interrupt,),
        )

    async def astream(self, *args: Any, **kwargs: Any):
        del args, kwargs
        if False:
            yield "messages", (AIMessageChunk(content=""), {})

    async def aupdate_state(
        self,
        config: RunnableConfig,
        values: dict[str, Any],
    ) -> None:
        del config, values


@pytest.mark.anyio
async def test_interrupted_graph_emits_agui_interrupt_outcome(
    concierge_db: ConciergeTestDatabase,
) -> None:
    interrupt = LangGraphInterrupt(
        id="budget-interrupt-1",
        value={
            "reason": "budget_conflict",
            "message": "当前方案估算 6200 CNY，超过预算 5000 CNY。",
            "budget": "5000",
            "currency": "CNY",
            "estimated_total": "6200",
            "over_by": "1200",
            "options": [
                {
                    "action": "raise_budget",
                    "new_budget": "6200",
                },
                {
                    "action": "keep_budget",
                },
                {
                    "action": "cancel",
                },
            ],
        },
        response_schema=BudgetDecision.model_json_schema(),
    )
    session, active = await prepare_active(
        concierge_db,
        content="帮我规划成都三天，预算五千。",
    )

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, InterruptingConciergeGraph(interrupt)),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(
                thread_id=str(concierge_db.conversation_id),
                messages=[
                    UserMessage(
                        id="user-1",
                        content="帮我规划成都三天，预算五千。",
                    )
                ],
            ),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    assert [event.type for event in events] == [
        EventType.RUN_STARTED,
        EventType.RUN_FINISHED,
    ]
    finished = events[-1]
    assert isinstance(finished, RunFinishedEvent)
    assert finished.outcome is not None
    assert finished.outcome.type == "interrupt"
    assert len(finished.outcome.interrupts) == 1
    agui_interrupt = finished.outcome.interrupts[0]
    assert agui_interrupt.id == "budget-interrupt-1"
    assert agui_interrupt.reason == "budget_conflict"
    assert agui_interrupt.response_schema is not None

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(
            Conversation,
            concierge_db.conversation_id,
        )
        messages = list(
            (
                await verify_session.scalars(
                    select(Message).where(Message.conversation_id == concierge_db.conversation_id)
                )
            ).all()
        )

    assert agent_run is not None
    assert agent_run.status == "interrupted"
    assert agent_run.finished_at is not None
    assert agent_run.duration_ms is not None
    assert messages == []
    assert conversation is not None
    assert conversation.processing_token is None
