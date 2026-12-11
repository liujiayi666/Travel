import uuid

import pytest
from langchain_core.language_models import FakeListChatModel

from app.concierge.context import ConciergeContext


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
