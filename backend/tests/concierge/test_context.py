import uuid
from datetime import datetime

import pytest
from langchain_core.language_models import FakeListChatModel

from app.agents.concierge.context import ConciergeContext


def test_context_enables_memory_extraction_by_default() -> None:
    context = ConciergeContext(
        chat_model=FakeListChatModel(responses=["测试回复"]),
        user_id=uuid.uuid4(),
    )

    assert context.memory_extraction_enabled is True
    assert context.memory_retrieval_enabled is True


def test_context_rejects_blank_system_prompt() -> None:
    with pytest.raises(ValueError, match="system_prompt"):
        ConciergeContext(
            chat_model=FakeListChatModel(responses=["测试回复"]),
            user_id=uuid.uuid4(),
            system_prompt="   ",
        )


def test_context_rejects_invalid_timezone() -> None:
    with pytest.raises(ValueError, match="unknown timezone"):
        ConciergeContext(
            chat_model=FakeListChatModel(responses=["测试回复"]),
            user_id=uuid.uuid4(),
            timezone="Mars/Olympus",
        )


def test_context_rejects_naive_current_time() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        ConciergeContext(
            chat_model=FakeListChatModel(responses=["测试回复"]),
            user_id=uuid.uuid4(),
            current_time=datetime(2026, 12, 14, 10, 30),
            timezone="Asia/Shanghai",
        )
