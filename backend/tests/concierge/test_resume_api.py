import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langgraph.types import Command
from langgraph.types import Interrupt as LangGraphInterrupt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.concierge.planner_adapter import BudgetDecision
from app.agents.models import AgentRun
from app.auth.dependencies import get_current_user
from app.conversations.models import Message
from app.core.config import settings
from app.core.db import get_db
from app.llm_langchain.dependencies import get_chat_runtime
from app.main import create_app
from tests.concierge.conftest import ConciergeTestDatabase
from tests.concierge.test_graph import RecordingChatModel


def parse_sse_events(body: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for frame in body.split("\n\n"):
        data_lines = [
            line.removeprefix("data:").strip()
            for line in frame.splitlines()
            if line.startswith("data:")
        ]
        if data_lines:
            events.append(json.loads("\n".join(data_lines)))
    return events


class ResumableConciergeGraph:
    def __init__(
        self,
        *,
        original_user_id: uuid.UUID,
        original_content: str,
        interrupt_id: str = "budget-interrupt-1",
        active: bool = True,
    ) -> None:
        self.original_user_id = original_user_id
        self.original_content = original_content
        self.interrupt_id = interrupt_id
        self.active = active
        self.resumed = False
        self.assistant_message_id: str | None = None
        self.inputs: list[object] = []

    def _snapshot(self) -> SimpleNamespace:
        messages: list[object] = [
            HumanMessage(
                id=str(self.original_user_id),
                content=self.original_content,
            )
        ]

        if self.resumed and self.assistant_message_id is not None:
            messages.append(
                AIMessage(
                    id=self.assistant_message_id,
                    content="已按确认后的预算生成行程。",
                )
            )
            interrupts: tuple[LangGraphInterrupt, ...] = ()
        elif self.active:
            interrupts = (
                LangGraphInterrupt(
                    id=self.interrupt_id,
                    value={
                        "reason": "budget_conflict",
                        "message": "当前方案超出预算。",
                        "budget": "5000",
                        "currency": "CNY",
                        "estimated_total": "6200",
                        "over_by": "1200",
                        "options": [],
                    },
                    response_schema=BudgetDecision.model_json_schema(),
                ),
            )
        else:
            interrupts = ()

        return SimpleNamespace(
            values={"messages": messages},
            interrupts=interrupts,
        )

    async def aget_state(self, config: Any) -> SimpleNamespace:
        del config
        return self._snapshot()

    async def astream(
        self,
        input: Any,
        *,
        config: Any,
        context: Any,
        stream_mode: list[str],
        subgraphs: bool = False,
    ) -> AsyncIterator[tuple[str, tuple[AIMessageChunk, dict[str, Any]]]]:
        del config, stream_mode, subgraphs
        self.inputs.append(input)
        assert isinstance(input, Command)
        self.assistant_message_id = str(context.assistant_message_id)
        self.resumed = True
        yield (
            "messages",
            (
                AIMessageChunk(
                    id=self.assistant_message_id,
                    content="已按确认后的预算生成行程。",
                ),
                {},
            ),
        )

    async def aupdate_state(
        self,
        config: Any,
        values: dict[str, Any],
    ) -> None:
        del config, values


@asynccontextmanager
async def make_client(
    database: ConciergeTestDatabase,
    *,
    graph: ResumableConciergeGraph,
) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with database.session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=database.user_id,
    )
    app.dependency_overrides[get_chat_runtime] = lambda: SimpleNamespace(
        provider="deepseek",
        model=RecordingChatModel(),
        max_output_tokens=8192,
    )
    app.state.concierge_graph = graph

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client

    app.dependency_overrides.clear()


def resume_payload(
    *,
    conversation_id: uuid.UUID,
    interrupt_id: str = "budget-interrupt-1",
    status: str = "resolved",
    payload: dict[str, str] | None = None,
) -> dict[str, object]:
    return {
        "threadId": str(conversation_id),
        "runId": str(uuid.uuid4()),
        "messages": [],
        "resume": [
            {
                "interruptId": interrupt_id,
                "status": status,
                "payload": payload,
            }
        ],
    }


async def persist_interrupted_run(
    database: ConciergeTestDatabase,
) -> uuid.UUID:
    async with database.session_factory() as session:
        run = AgentRun(
            user_id=database.user_id,
            conversation_id=database.conversation_id,
            provider_name="deepseek",
            model="recording-chat-model",
            status="interrupted",
            finished_at=datetime.now(UTC),
            duration_ms=0,
            step_count=0,
            input_tokens=0,
            output_tokens=0,
        )
        session.add(run)
        await session.commit()
        return run.id


@pytest.mark.anyio
async def test_resume_api_completes_paused_run_and_persists_exchange(
    concierge_db: ConciergeTestDatabase,
) -> None:
    original_user_id = uuid.uuid4()
    original_content = "帮我规划成都三天，预算五千。"
    graph = ResumableConciergeGraph(
        original_user_id=original_user_id,
        original_content=original_content,
    )
    interrupted_run_id = await persist_interrupted_run(concierge_db)

    async with make_client(concierge_db, graph=graph) as client:
        response = await client.post(
            f"/api/v1/conversations/{concierge_db.conversation_id}/messages/stream",
            headers={"origin": settings.frontend_origin},
            json=resume_payload(
                conversation_id=concierge_db.conversation_id,
                payload={
                    "action": "raise_budget",
                    "new_budget": "6200",
                },
            ),
        )

    assert response.status_code == 200
    events = parse_sse_events(response.text)
    event_types = [event["type"] for event in events]
    assert event_types[:2] == [
        "RUN_STARTED",
        "TEXT_MESSAGE_START",
    ]
    assert event_types[-3:] == [
        "TEXT_MESSAGE_END",
        "MESSAGES_SNAPSHOT",
        "RUN_FINISHED",
    ]
    assert all(event_type == "TEXT_MESSAGE_CONTENT" for event_type in event_types[2:-3])
    assert len(graph.inputs) == 1
    resume_input = graph.inputs[0]
    assert isinstance(resume_input, Command)
    assert resume_input.resume == {
        "action": "raise_budget",
        "new_budget": "6200",
    }

    async with concierge_db.session_factory() as session:
        messages = list(
            (
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == concierge_db.conversation_id)
                    .order_by(
                        Message.created_at.asc(),
                        Message.id.asc(),
                    )
                )
            ).all()
        )
        runs = list(
            (
                await session.scalars(
                    select(AgentRun)
                    .where(AgentRun.conversation_id == concierge_db.conversation_id)
                    .order_by(AgentRun.started_at.asc())
                )
            ).all()
        )

    assert [message.role for message in messages] == ["user", "assistant"]
    assert messages[0].id == original_user_id
    assert messages[0].content == original_content
    assert messages[1].content == "已按确认后的预算生成行程。"
    assert len(runs) == 2
    old_run = next(run for run in runs if run.id == interrupted_run_id)
    new_run = next(run for run in runs if run.id != interrupted_run_id)
    assert old_run.status == "interrupted"
    assert new_run.status == "completed"
    assert new_run.user_message_id == original_user_id
    assert new_run.assistant_message_id == messages[1].id


@pytest.mark.anyio
async def test_resume_api_maps_cancelled_status_to_budget_cancel(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = ResumableConciergeGraph(
        original_user_id=uuid.uuid4(),
        original_content="帮我规划成都三天，预算五千。",
    )

    async with make_client(concierge_db, graph=graph) as client:
        response = await client.post(
            f"/api/v1/conversations/{concierge_db.conversation_id}/messages/stream",
            headers={"origin": settings.frontend_origin},
            json=resume_payload(
                conversation_id=concierge_db.conversation_id,
                status="cancelled",
                payload=None,
            ),
        )

    assert response.status_code == 200
    resume_input = graph.inputs[0]
    assert isinstance(resume_input, Command)
    assert resume_input.resume == {"action": "cancel"}


@pytest.mark.anyio
async def test_resume_api_rejects_unknown_interrupt_id(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = ResumableConciergeGraph(
        original_user_id=uuid.uuid4(),
        original_content="帮我规划成都三天，预算五千。",
    )

    async with make_client(concierge_db, graph=graph) as client:
        response = await client.post(
            f"/api/v1/conversations/{concierge_db.conversation_id}/messages/stream",
            headers={"origin": settings.frontend_origin},
            json=resume_payload(
                conversation_id=concierge_db.conversation_id,
                interrupt_id="wrong-interrupt",
                payload={"action": "cancel"},
            ),
        )

    assert response.status_code == 409
    assert graph.inputs == []


@pytest.mark.anyio
async def test_resume_api_rejects_invalid_budget_decision(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = ResumableConciergeGraph(
        original_user_id=uuid.uuid4(),
        original_content="帮我规划成都三天，预算五千。",
    )

    async with make_client(concierge_db, graph=graph) as client:
        response = await client.post(
            f"/api/v1/conversations/{concierge_db.conversation_id}/messages/stream",
            headers={"origin": settings.frontend_origin},
            json=resume_payload(
                conversation_id=concierge_db.conversation_id,
                payload={"action": "unknown"},
            ),
        )

    assert response.status_code == 422
    assert graph.inputs == []
