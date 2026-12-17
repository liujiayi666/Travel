import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from anyio import CancelScope
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.context import AgentRuntimeContext
from app.agents.errors import AgentTokenBudgetExceededError
from app.agents.planner.preview import ItineraryPreviewArtifact
from app.agents.tools.errors import ToolError
from app.agents.trace import AgentRunTrace
from app.agents.trace_service import (
    cancel_agent_run,
    complete_agent_run,
    fail_agent_run,
    interrupt_agent_run,
)
from app.conversations.errors import ConversationBusyError, ConversationNotFoundError
from app.conversations.models import Conversation, Message
from app.conversations.pagination import (
    MessageCursor,
    decode_message_cursor,
    encode_message_cursor,
)
from app.core.config import settings
from app.llm_langchain.errors import (
    LangChainOutputTruncatedError,
    LangChainProviderError,
    LangChainResponseError,
    LangChainTimeoutError,
)
from app.llm_langchain.usage import LlmPricing

logger = logging.getLogger(__name__)

DEFAULT_CONVERSATION_TITLE = "New conversation"
MAX_TITLE_CHARS = 50


@dataclass(frozen=True)
class PreparedConversationRun:
    conversation: Conversation
    content: str
    lease_token: uuid.UUID
    runtime_context: AgentRuntimeContext
    history_messages: tuple[Message, ...]


@dataclass(frozen=True)
class MessagePage:
    items: list[Message]
    has_more: bool
    next_cursor: str | None


async def list_conversations(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    limit: int = 10,
    offset: int = 0,
) -> list[Conversation]:
    """List conversations for a user with pagination."""
    result = (
        await session.scalars(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()

    return list(result)


async def list_messages(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int = 10,
    cursor: str | None = None,
) -> MessagePage:
    """List messages for an owned conversation with pagination."""
    owned_conversation_id = await session.scalar(
        select(Conversation.id).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
    )
    if owned_conversation_id is None:
        raise ConversationNotFoundError()

    decoded_cursor = (
        decode_message_cursor(cursor, conversation_id=conversation_id)
        if cursor is not None
        else None
    )

    return await _list_message_page(
        session,
        conversation_id=conversation_id,
        limit=limit,
        cursor=decoded_cursor,
    )


async def _list_message_page(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    limit: int,
    cursor: MessageCursor | None,
) -> MessagePage:
    conditions = [Message.conversation_id == conversation_id]
    if cursor is not None:
        conditions.append(
            or_(
                Message.created_at < cursor.created_at,
                and_(
                    Message.created_at == cursor.created_at,
                    Message.id < cursor.message_id,
                ),
            )
        )

    messages = (
        await session.scalars(
            select(Message)
            .where(*conditions)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit + 1)
        )
    ).all()
    has_more = len(messages) > limit
    visible_messages = list(messages[:limit])

    if not visible_messages:
        return MessagePage(items=[], has_more=False, next_cursor=None)

    visible_messages.reverse()
    oldest_message = visible_messages[0]
    next_cursor = (
        encode_message_cursor(
            MessageCursor(
                version=1,
                conversation_id=conversation_id,
                created_at=oldest_message.created_at,
                message_id=oldest_message.id,
            )
        )
        if has_more
        else None
    )

    return MessagePage(
        items=visible_messages,
        has_more=has_more,
        next_cursor=next_cursor,
    )


async def _list_recent_messages(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    limit: int = 10,
    offset: int = 0,
) -> list[Message]:
    messages = (
        await session.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                or_(
                    Message.role == "user",
                    Message.status == "completed",
                ),
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    if not messages:
        return []
    return list(reversed(messages))


def build_conversation_title(content: str) -> str:
    """Build a deterministic title from the first user message."""
    normalized = " ".join(content.split())
    return normalized[:MAX_TITLE_CHARS] or DEFAULT_CONVERSATION_TITLE


async def _persist_exchange(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    lease_token: uuid.UUID,
    content: str,
    assistant_content: str,
    assistant_artifact: ItineraryPreviewArtifact | None = None,
    user_message_id: uuid.UUID | None = None,
    assistant_message_id: uuid.UUID | None = None,
    agent_run_id: uuid.UUID | None = None,
    trace: AgentRunTrace | None = None,
    duration_ms: int | None = None,
    estimated_cost_usd: Decimal | None = None,
) -> tuple[Message, Message]:
    conversation = (
        await session.execute(
            select(Conversation)
            .where(Conversation.id == conversation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()

    if conversation is None:
        await session.rollback()
        raise ConversationNotFoundError()

    if conversation.processing_token != lease_token:
        await session.rollback()
        raise ConversationBusyError()

    user_created_at = datetime.now(UTC)
    assistant_created_at = max(
        datetime.now(UTC),
        user_created_at + timedelta(microseconds=1),
    )

    user_message = Message(
        id=user_message_id or uuid.uuid4(),
        conversation_id=conversation.id,
        role="user",
        content=content,
        status="completed",
        created_at=user_created_at,
    )
    assistant_message = Message(
        id=assistant_message_id or uuid.uuid4(),
        conversation_id=conversation.id,
        role="assistant",
        content=assistant_content,
        status="completed",
        artifact=(
            assistant_artifact.model_dump(mode="json") if assistant_artifact is not None else None
        ),
        created_at=assistant_created_at,
    )

    conversation.updated_at = assistant_created_at
    conversation.processing_token = None
    conversation.processing_expires_at = None

    session.add_all([conversation, user_message, assistant_message])

    try:
        # Message UUIDs exist only after flush.
        await session.flush()

        if agent_run_id is not None:
            if trace is None or duration_ms is None:
                raise ValueError("Completed agent run requires trace and duration")

            await complete_agent_run(
                session,
                agent_run_id=agent_run_id,
                user_message_id=user_message.id,
                assistant_message_id=assistant_message.id,
                trace=trace,
                duration_ms=duration_ms,
                estimated_cost_usd=estimated_cost_usd,
            )

        # The only commit point for a successful exchange.
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    return user_message, assistant_message


async def persist_cancelled_exchange(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    lease_token: uuid.UUID,
    content: str,
    partial_assistant_content: str,
    user_message_id: uuid.UUID,
    assistant_message_id: uuid.UUID,
    agent_run_id: uuid.UUID,
    trace: AgentRunTrace,
    duration_ms: int,
    estimated_cost_usd: Decimal | None,
) -> tuple[Message, Message | None]:
    """Persist a user stop and its partial assistant text in one transaction."""
    with CancelScope(shield=True):
        try:
            conversation = (
                await session.execute(
                    select(Conversation)
                    .where(Conversation.id == conversation_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).scalar_one_or_none()

            if conversation is None:
                raise ConversationNotFoundError()
            if conversation.processing_token != lease_token:
                raise ConversationBusyError()

            now = datetime.now(UTC)
            user_message = Message(
                id=user_message_id,
                conversation_id=conversation.id,
                role="user",
                content=content,
                status="completed",
                created_at=now,
            )
            partial = partial_assistant_content
            assistant_message = (
                Message(
                    id=assistant_message_id,
                    conversation_id=conversation.id,
                    role="assistant",
                    content=partial,
                    status="cancelled",
                    created_at=max(
                        datetime.now(UTC),
                        now + timedelta(microseconds=1),
                    ),
                )
                if partial.strip()
                else None
            )

            conversation.updated_at = (
                assistant_message.created_at
                if assistant_message is not None
                else user_message.created_at
            )
            conversation.processing_token = None
            conversation.processing_expires_at = None
            session.add(user_message)
            if assistant_message is not None:
                session.add(assistant_message)
            await session.flush()

            finalized = await cancel_agent_run(
                session,
                agent_run_id=agent_run_id,
                user_message_id=user_message.id,
                assistant_message_id=(
                    assistant_message.id if assistant_message is not None else None
                ),
                trace=trace,
                duration_ms=duration_ms,
                estimated_cost_usd=estimated_cost_usd,
            )
            if not finalized:
                raise RuntimeError("Agent run was already terminal during cancellation")

            await session.commit()
            return user_message, assistant_message
        except Exception:
            await session.rollback()
            raise
    raise RuntimeError("Cancelled exchange persistence was interrupted")


async def prepare_conversation_run(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    content: str,
) -> PreparedConversationRun:
    conversation, lease_token = await _claim_conversation_lease(
        session,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    try:
        history = await _list_recent_messages(
            session,
            conversation_id=conversation_id,
            limit=settings.chat_context_max_messages,
        )

        await session.commit()
    except Exception:
        await session.rollback()
        raise

    zone = ZoneInfo(settings.app_timezone)
    runtime_context = AgentRuntimeContext(
        user_id=user_id,
        conversation_id=conversation_id,
        current_time=datetime.now(zone),
        timezone=settings.app_timezone,
    )

    return PreparedConversationRun(
        conversation=conversation,
        content=content,
        lease_token=lease_token,
        runtime_context=runtime_context,
        history_messages=tuple(history),
    )


async def _claim_conversation_lease(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> tuple[Conversation, uuid.UUID]:
    lease_token = uuid.uuid4()

    claim_statement = (
        update(Conversation)
        .where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            or_(
                Conversation.processing_token.is_(None),
                Conversation.processing_expires_at <= func.now(),
            ),
        )
        .values(
            processing_token=lease_token,
            processing_expires_at=(
                func.now() + timedelta(seconds=settings.conversation_lease_seconds)
            ),
        )
        .returning(Conversation)
        .execution_options(synchronize_session=False)
    )

    conversation = (await session.execute(claim_statement)).scalar_one_or_none()

    if conversation is None:
        owned_conversation_id = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
        )
        await session.rollback()

        if owned_conversation_id is None:
            raise ConversationNotFoundError()

        raise ConversationBusyError()

    return conversation, lease_token


async def create_conversation(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    message: str,
) -> Conversation:
    """Create a conversation titled from the client's first message."""
    conversation = Conversation(
        user_id=user_id,
        title=build_conversation_title(message),
    )
    session.add(conversation)
    try:
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return conversation


async def _release_conversation_lease(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    lease_token: uuid.UUID,
) -> None:
    try:
        await session.execute(
            update(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.processing_token == lease_token,
            )
            .values(
                processing_token=None,
                processing_expires_at=None,
            )
            .execution_options(synchronize_session=False)
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise


async def release_conversation_lease_safely(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    lease_token: uuid.UUID,
) -> None:
    with CancelScope(shield=True):
        await _release_conversation_lease(
            session,
            conversation_id=conversation_id,
            lease_token=lease_token,
        )


def failure_code(exc: Exception) -> str:
    if isinstance(exc, LangChainTimeoutError):
        return "llm_timeout"

    if isinstance(
        exc,
        (
            LangChainProviderError,
            LangChainResponseError,
            LangChainOutputTruncatedError,
        ),
    ):
        return "llm_provider_error"

    if isinstance(exc, AgentTokenBudgetExceededError):
        return exc.code

    if isinstance(exc, ToolError):
        return exc.code

    if isinstance(exc, ConversationBusyError):
        return "conversation_busy"

    if isinstance(exc, ConversationNotFoundError):
        return "conversation_not_found"

    return "internal_error"


async def persist_exchange(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    lease_token: uuid.UUID,
    content: str,
    assistant_content: str,
    assistant_artifact: ItineraryPreviewArtifact | None = None,
    user_message_id: uuid.UUID | None = None,
    assistant_message_id: uuid.UUID | None = None,
    agent_run_id: uuid.UUID | None = None,
    trace: AgentRunTrace | None = None,
    duration_ms: int | None = None,
    estimated_cost_usd: Decimal | None = None,
) -> tuple[Message, Message]:
    return await _persist_exchange(
        session,
        conversation_id=conversation_id,
        lease_token=lease_token,
        content=content,
        assistant_content=assistant_content,
        assistant_artifact=assistant_artifact,
        user_message_id=user_message_id,
        assistant_message_id=assistant_message_id,
        agent_run_id=agent_run_id,
        trace=trace,
        duration_ms=duration_ms,
        estimated_cost_usd=estimated_cost_usd,
    )


async def persist_failed_run_safely(
    session: AsyncSession,
    *,
    agent_run_id: uuid.UUID | None,
    failure_code_value: str,
    trace: AgentRunTrace,
    duration_ms: int,
    estimated_cost_usd: Decimal | None,
) -> None:
    if agent_run_id is None:
        return

    with CancelScope(shield=True):
        try:
            finalized = await fail_agent_run(
                session,
                agent_run_id=agent_run_id,
                failure_code=failure_code_value,
                trace=trace,
                duration_ms=duration_ms,
                estimated_cost_usd=estimated_cost_usd,
            )

            if not finalized:
                await session.rollback()
                logger.warning(
                    "Agent run was already terminal",
                    extra={"run_id": agent_run_id},
                )
                return

            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception(
                "Failed to persist failed agent run",
                extra={
                    "run_id": agent_run_id,
                    "failure_code": failure_code_value,
                },
            )


async def persist_interrupted_run_safely(
    session: AsyncSession,
    *,
    agent_run_id: uuid.UUID | None,
    trace: AgentRunTrace,
    duration_ms: int,
    estimated_cost_usd: Decimal | None,
) -> None:
    if agent_run_id is None:
        return

    with CancelScope(shield=True):
        try:
            finalized = await interrupt_agent_run(
                session,
                agent_run_id=agent_run_id,
                trace=trace,
                duration_ms=duration_ms,
                estimated_cost_usd=estimated_cost_usd,
            )

            if not finalized:
                await session.rollback()
                logger.warning(
                    "Agent run was already terminal",
                    extra={"run_id": agent_run_id},
                )
                return

            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception(
                "Failed to persist interrupted agent run",
                extra={"run_id": agent_run_id},
            )


async def persist_cancelled_run_safely(
    session: AsyncSession,
    *,
    agent_run_id: uuid.UUID | None,
    trace: AgentRunTrace,
    duration_ms: int,
    estimated_cost_usd: Decimal | None,
) -> None:
    if agent_run_id is None:
        return

    with CancelScope(shield=True):
        try:
            finalized = await cancel_agent_run(
                session,
                agent_run_id=agent_run_id,
                trace=trace,
                duration_ms=duration_ms,
                estimated_cost_usd=estimated_cost_usd,
            )

            if not finalized:
                await session.rollback()
                logger.warning(
                    "Agent run was already terminal",
                    extra={"run_id": agent_run_id},
                )
                return

            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception(
                "Failed to persist cancelled agent run",
                extra={"run_id": agent_run_id},
            )


def elapsed_ms(started_monotonic: float) -> int:
    return max(0, round((time.perf_counter() - started_monotonic) * 1000))


def current_pricing() -> LlmPricing | None:
    if (
        settings.llm_input_cost_per_million_usd is None
        or settings.llm_output_cost_per_million_usd is None
    ):
        return None

    return LlmPricing(
        input_usd_per_million=settings.llm_input_cost_per_million_usd,
        output_usd_per_million=settings.llm_output_cost_per_million_usd,
    )


def estimate_cost(
    trace: AgentRunTrace,
    pricing: LlmPricing | None,
) -> Decimal | None:
    return pricing.estimate_cost(trace.usage) if pricing is not None else None
