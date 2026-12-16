import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.models import AgentRun
from app.agents.trace_service import create_agent_run
from app.conversations.service import (
    PreparedConversationRun,
    prepare_conversation_run,
    release_conversation_lease_safely,
)
from app.core.config import settings


@dataclass(frozen=True, slots=True)
class ActiveConciergeRun:
    agent_run: AgentRun
    prepared: PreparedConversationRun
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID


async def prepare_concierge_run(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    content: str,
    provider_name: str,
    model: str,
) -> ActiveConciergeRun:
    return await _prepare_active_concierge_run(
        session,
        user_id=user_id,
        conversation_id=conversation_id,
        content=content,
        user_message_id=None,
        provider_name=provider_name,
        model=model,
    )


async def prepare_concierge_resume_run(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    content: str,
    user_message_id: uuid.UUID,
    provider_name: str,
    model: str,
) -> ActiveConciergeRun:
    return await _prepare_active_concierge_run(
        session,
        user_id=user_id,
        conversation_id=conversation_id,
        content=content,
        user_message_id=user_message_id,
        provider_name=provider_name,
        model=model,
    )


async def _prepare_active_concierge_run(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    content: str,
    user_message_id: uuid.UUID | None,
    provider_name: str,
    model: str,
) -> ActiveConciergeRun:
    prepared = await prepare_conversation_run(
        session,
        user_id=user_id,
        conversation_id=conversation_id,
        content=content,
    )

    try:
        await _expire_stale_running_runs(
            session,
            conversation_id=conversation_id,
        )
        agent_run = await create_agent_run(
            session,
            user_id=user_id,
            conversation_id=conversation_id,
            provider_name=provider_name,
            model=model,
        )
    except Exception:
        await release_conversation_lease_safely(
            session,
            conversation_id=conversation_id,
            lease_token=prepared.lease_token,
        )
        raise

    resolved_user_message_id = user_message_id if user_message_id is not None else uuid.uuid4()

    return ActiveConciergeRun(
        agent_run=agent_run,
        prepared=prepared,
        user_message_id=resolved_user_message_id,
        assistant_message_id=uuid.uuid4(),
    )


async def _expire_stale_running_runs(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
) -> None:
    now = datetime.now(UTC)
    stale_before = now - timedelta(seconds=settings.agent_run_timeout)
    stale_runs = (
        await session.scalars(
            select(AgentRun)
            .where(
                AgentRun.conversation_id == conversation_id,
                AgentRun.status == "running",
                AgentRun.started_at < stale_before,
            )
            .with_for_update()
        )
    ).all()

    for run in stale_runs:
        run.status = "failed"
        run.failure_code = "run_interrupted"
        run.finished_at = now
        run.duration_ms = max(
            0,
            round((now - run.started_at).total_seconds() * 1000),
        )
