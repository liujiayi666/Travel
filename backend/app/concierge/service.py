import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.models import AgentRun
from app.agent.trace_service import create_agent_run
from app.conversations.service import (
    PreparedConversationRun,
    prepare_conversation_run,
    release_conversation_lease_safely,
)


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
    prepared = await prepare_conversation_run(
        session,
        user_id=user_id,
        conversation_id=conversation_id,
        content=content,
    )

    try:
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

    return ActiveConciergeRun(
        agent_run=agent_run,
        prepared=prepared,
        user_message_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
    )
