import pytest
from langchain_core.exceptions import ModelTimeoutError
from langchain_core.messages import AIMessage, HumanMessage

from app.agents.planner.models import TravelRequestDraft
from app.llm_langchain.errors import (
    LangChainOutputTruncatedError,
    LangChainResponseError,
    LangChainTimeoutError,
)
from app.llm_langchain.results import (
    require_completed_message,
    require_structured_output,
    require_usage,
    translate_provider_errors,
)


def _usage() -> dict[str, int]:
    return {
        "input_tokens": 3,
        "output_tokens": 5,
        "total_tokens": 8,
    }


def test_text_response_uses_native_langchain_message_and_usage_metadata() -> None:
    message = AIMessage(
        content="连接成功",
        usage_metadata=_usage(),
    )

    completed = require_completed_message(message)

    assert require_usage(completed) == _usage()


def test_completed_message_rejects_non_ai_message() -> None:
    with pytest.raises(LangChainResponseError, match="AIMessage"):
        require_completed_message(HumanMessage(content="你好"))


def test_usage_is_required_for_success() -> None:
    message = AIMessage(content="ok")

    with pytest.raises(LangChainResponseError, match="usage metadata"):
        require_usage(message)


def test_completed_message_preserves_usage_for_truncated_output() -> None:
    message = AIMessage(
        content="partial",
        usage_metadata=_usage(),
        response_metadata={"finish_reason": "length"},
    )

    with pytest.raises(LangChainOutputTruncatedError) as exc_info:
        require_completed_message(message)

    assert exc_info.value.usage == _usage()


def test_completed_message_allows_missing_usage_when_truncated() -> None:
    message = AIMessage(
        content="partial",
        response_metadata={"finish_reason": "length"},
    )

    with pytest.raises(LangChainOutputTruncatedError) as exc_info:
        require_completed_message(message)

    assert exc_info.value.usage is None


def test_translate_provider_errors_maps_langchain_timeout() -> None:
    with pytest.raises(LangChainTimeoutError), translate_provider_errors():
        raise ModelTimeoutError("timeout")


def test_require_structured_output_returns_parsed_model_and_raw_message() -> None:
    parsed = TravelRequestDraft(destination="里斯本", days=5)
    raw = AIMessage(content="", usage_metadata=_usage())

    result, raw_message = require_structured_output(
        {
            "raw": raw,
            "parsed": parsed,
            "parsing_error": None,
        },
        model_type=TravelRequestDraft,
    )

    assert result is parsed
    assert raw_message is raw


def test_require_structured_output_rejects_parsing_error() -> None:
    with pytest.raises(LangChainResponseError, match="invalid structured output"):
        require_structured_output(
            {
                "raw": AIMessage(content="", usage_metadata=_usage()),
                "parsed": None,
                "parsing_error": ValueError("invalid"),
            },
            model_type=TravelRequestDraft,
        )


def test_require_structured_output_rejects_wrong_model_type() -> None:
    with pytest.raises(LangChainResponseError, match="expected TravelRequestDraft"):
        require_structured_output(
            {
                "raw": AIMessage(content="", usage_metadata=_usage()),
                "parsed": {"destination": "里斯本"},
                "parsing_error": None,
            },
            model_type=TravelRequestDraft,
        )


def test_require_structured_output_reports_missing_structured_tool_call() -> None:
    with pytest.raises(LangChainResponseError, match=r"tool_calls=\('OtherTool',\)"):
        require_structured_output(
            {
                "raw": AIMessage(
                    content="",
                    usage_metadata=_usage(),
                    tool_calls=[
                        {
                            "name": "OtherTool",
                            "args": {},
                            "id": "call_other",
                            "type": "tool_call",
                        }
                    ],
                ),
                "parsed": None,
                "parsing_error": None,
            },
            model_type=TravelRequestDraft,
        )
