import pytest
from ag_ui.core import RunAgentInput, UserMessage

from app.conversations.ag_ui_service import latest_ag_ui_user_content


def test_latest_ag_ui_user_content_returns_latest_trimmed_user_message() -> None:
    payload = RunAgentInput(
        thread_id="thread-1",
        run_id="run-1",
        messages=[
            UserMessage(id="message-1", content="older"),
            UserMessage(id="message-2", content="  latest request  "),
        ],
    )

    assert latest_ag_ui_user_content(payload) == "latest request"


def test_latest_ag_ui_user_content_rejects_input_without_user_message() -> None:
    payload = RunAgentInput(
        thread_id="thread-1",
        run_id="run-1",
        messages=[],
    )

    with pytest.raises(ValueError, match="must contain a user message"):
        latest_ag_ui_user_content(payload)
