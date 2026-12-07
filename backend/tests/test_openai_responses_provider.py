import json
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest
from openai import AsyncOpenAI

from app.agent.contracts import ToolDefinition
from app.llm.contracts import (
    LlmMessage,
    LlmModelResponseCompleted,
    LlmReasoningItem,
    LlmRequest,
    LlmResponse,
    LlmStructuredOutputResult,
    LlmStructuredOutputSpec,
    LlmTextDelta,
    LlmToolCallsMessage,
    LlmUsage,
)
from app.llm.errors import (
    LlmOutputTruncatedError,
    LlmProviderError,
)
from app.llm.openai_compatible_provider import OpenAICompatibleProvider
from app.llm.openai_responses_provider import (
    OpenAIResponsesProvider,
    to_sdk_tool,
)
from app.planner.models import DayPlanDraft, TravelRequestDraft
from app.planner.structured import (
    StructuredOutputError,
    parse_structured_output,
)

TEST_USAGE = SimpleNamespace(
    input_tokens=12,
    output_tokens=4,
    total_tokens=16,
)

VALID_TRAVEL_REQUEST = {
    "destination": "杭州",
    "destination_ambiguous": False,
    "days": 2,
    "travelers": 2,
    "budget": None,
    "currency": None,
    "departure_city": None,
    "start_date": None,
    "end_date": None,
    "interests": ["西湖"],
    "must_visit": [],
    "travel_style": "balanced",
    "accommodation_preference": None,
    "transportation_preference": None,
}

STRICT_TRAVEL_TOOL = ToolDefinition(
    name="submit_travel_request",
    description="Submit travel requirements.",
    parameters=TravelRequestDraft.model_json_schema(),
    strict=True,
)

STRICT_DAY_PLAN_TOOL = ToolDefinition(
    name="submit_day_plan",
    description="Submit one itinerary day.",
    parameters=DayPlanDraft.model_json_schema(),
    strict=True,
)


class FakeAsyncStream:
    def __init__(self, events: list[object]) -> None:
        self.events = events
        self.index = 0
        self.closed = False

    def __aiter__(self) -> "FakeAsyncStream":
        return self

    async def __anext__(self):
        if self.index >= len(self.events):
            raise StopAsyncIteration
        event = self.events[self.index]
        self.index += 1
        return event

    async def close(self) -> None:
        self.closed = True


class FakeReasoningItem:
    type = "reasoning"

    def model_dump(self, *, mode: str, exclude_none: bool) -> dict:
        assert mode == "json"
        assert exclude_none is True
        return {
            "id": "rs_1",
            "type": "reasoning",
            "summary": [],
            "encrypted_content": "encrypted-reasoning",
        }


def make_client(create_result: object) -> tuple[AsyncOpenAI, AsyncMock]:
    create = AsyncMock(return_value=create_result)
    return cast(
        AsyncOpenAI,
        SimpleNamespace(responses=SimpleNamespace(create=create)),
    ), create


def make_provider(client: AsyncOpenAI) -> OpenAIResponsesProvider:
    return OpenAIResponsesProvider(client, "test-model", max_tokens=1000)


def get_await_args(create: AsyncMock):
    await_args = create.await_args
    assert await_args is not None
    return await_args


def make_message(
    text: str,
    *,
    phase: str | None = "final_answer",
) -> SimpleNamespace:
    return SimpleNamespace(
        type="message",
        role="assistant",
        phase=phase,
        content=[SimpleNamespace(type="output_text", text=text)],
    )


def make_function_call(
    *,
    call_id: str = "call_1",
    name: str = "get_weather",
    arguments: str = '{"city":"杭州"}',
) -> SimpleNamespace:
    return SimpleNamespace(
        type="function_call",
        id=f"fc_{call_id}",
        call_id=call_id,
        name=name,
        arguments=arguments,
    )


def make_response(
    output: list[object],
    *,
    status: str = "completed",
    incomplete_reason: str | None = None,
    error: object | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        output=output,
        status=status,
        error=error,
        usage=TEST_USAGE,
        incomplete_details=SimpleNamespace(reason=incomplete_reason),
    )


def assert_strict_schema(node: object) -> None:
    if not isinstance(node, dict):
        return

    assert "default" not in node
    properties = node.get("properties")
    if isinstance(properties, dict):
        assert node.get("required") == list(properties.keys())
        assert node.get("additionalProperties") is False

    for value in node.values():
        assert_strict_schema(value)


@pytest.mark.anyio
async def test_complete_maps_text_and_closes_request_contract() -> None:
    client, create = make_client(make_response([make_message("杭州适合周末。")]))
    provider = make_provider(client)

    response = await provider.complete(
        LlmRequest(
            items=(LlmMessage(role="user", content="杭州周末去哪？"),),
            max_output_tokens=512,
            temperature=0.0,
        )
    )

    assert response.message is not None
    assert response.message.content == "杭州适合周末。"
    arguments = get_await_args(create).kwargs
    assert arguments["store"] is False
    assert arguments["include"] == ["reasoning.encrypted_content"]
    assert arguments["max_output_tokens"] == 512
    assert arguments["temperature"] == 0.0


@pytest.mark.anyio
async def test_strict_function_tool_uses_normalized_schema() -> None:
    client, create = make_client(
        make_response(
            [
                make_function_call(
                    name="submit_travel_request",
                    arguments=json.dumps(VALID_TRAVEL_REQUEST),
                )
            ]
        )
    )
    provider = make_provider(client)

    response = await provider.complete(
        LlmRequest(
            items=(LlmMessage(role="user", content="杭州两天"),),
            tools=(STRICT_TRAVEL_TOOL,),
            tool_choice="required",
        )
    )

    assert response.message is None
    assert response.tool_calls[0].name == "submit_travel_request"
    tool = get_await_args(create).kwargs["tools"][0]
    assert tool["strict"] is True
    assert_strict_schema(tool["parameters"])


def test_day_plan_strict_tool_normalizes_nested_definitions() -> None:
    sdk_tool = to_sdk_tool(STRICT_DAY_PLAN_TOOL)

    assert sdk_tool["strict"] is True
    assert_strict_schema(sdk_tool["parameters"])


@pytest.mark.anyio
async def test_function_call_replays_reasoning_and_preserves_item_id() -> None:
    client, _ = make_client(make_response([FakeReasoningItem(), make_function_call()]))
    provider = make_provider(client)

    response = await provider.complete(
        LlmRequest(items=(LlmMessage(role="user", content="查天气"),))
    )

    assert isinstance(response.output_items[0], LlmReasoningItem)
    assert isinstance(response.output_items[1], LlmToolCallsMessage)
    assert response.tool_calls[0].provider_metadata == {"item_id": "fc_call_1"}


@pytest.mark.anyio
async def test_structured_output_uses_text_format_and_returns_data() -> None:
    client, create = make_client(make_response([make_message(json.dumps(VALID_TRAVEL_REQUEST))]))
    provider = make_provider(client)
    structured_output = LlmStructuredOutputSpec(
        name="travel_request",
        description="Structured travel requirements.",
        json_schema=TravelRequestDraft.model_json_schema(),
    )

    response = await provider.complete(
        LlmRequest(
            items=(LlmMessage(role="user", content="杭州两天"),),
            structured_output=structured_output,
        )
    )

    assert response.message is None
    assert response.structured_output is not None
    assert response.structured_output.data == VALID_TRAVEL_REQUEST
    arguments = get_await_args(create).kwargs
    assert "tools" not in arguments
    assert arguments["text"]["format"]["strict"] is True
    assert_strict_schema(arguments["text"]["format"]["schema"])


@pytest.mark.anyio
async def test_refusal_is_returned_as_assistant_text() -> None:
    refusal = SimpleNamespace(
        type="message",
        role="assistant",
        phase="final_answer",
        content=[
            SimpleNamespace(
                type="refusal",
                refusal="I can't help with that request.",
            )
        ],
    )
    client, _ = make_client(make_response([refusal]))
    provider = make_provider(client)

    response = await provider.complete(
        LlmRequest(items=(LlmMessage(role="user", content="危险请求"),))
    )

    assert response.message is not None
    assert response.message.content == "I can't help with that request."


@pytest.mark.anyio
async def test_invalid_structured_json_is_provider_error() -> None:
    client, _ = make_client(make_response([make_message("{not-json")]))
    provider = make_provider(client)

    with pytest.raises(LlmProviderError, match="invalid JSON"):
        await provider.complete(
            LlmRequest(
                items=(LlmMessage(role="user", content="杭州两天"),),
                structured_output=LlmStructuredOutputSpec(
                    name="travel_request",
                    json_schema=TravelRequestDraft.model_json_schema(),
                ),
            )
        )


@pytest.mark.anyio
async def test_stream_emits_text_delta_and_completed_response() -> None:
    completed = make_response([make_message("杭州适合周末。")])
    stream = FakeAsyncStream(
        [
            SimpleNamespace(
                type="response.output_item.added",
                output_index=0,
                item=SimpleNamespace(type="message", phase="final_answer"),
            ),
            SimpleNamespace(
                type="response.output_text.delta",
                output_index=0,
                delta="杭州适合",
            ),
            SimpleNamespace(
                type="response.output_text.delta",
                output_index=0,
                delta="周末。",
            ),
            SimpleNamespace(type="response.completed", response=completed),
        ]
    )
    client, _ = make_client(stream)
    provider = make_provider(client)

    events = [
        event
        async for event in provider.stream(
            LlmRequest(items=(LlmMessage(role="user", content="杭州周末"),))
        )
    ]

    assert [event.text for event in events if isinstance(event, LlmTextDelta)] == [
        "杭州适合",
        "周末。",
    ]
    assert len([event for event in events if isinstance(event, LlmModelResponseCompleted)]) == 1
    assert stream.closed is True


@pytest.mark.anyio
async def test_stream_emits_refusal_delta() -> None:
    refusal = SimpleNamespace(
        type="message",
        role="assistant",
        phase="final_answer",
        content=[
            SimpleNamespace(
                type="refusal",
                refusal="I can't help with that request.",
            )
        ],
    )
    completed = make_response([refusal])
    stream = FakeAsyncStream(
        [
            SimpleNamespace(
                type="response.refusal.delta",
                delta="I can't help",
            ),
            SimpleNamespace(
                type="response.refusal.delta",
                delta=" with that request.",
            ),
            SimpleNamespace(type="response.completed", response=completed),
        ]
    )
    client, _ = make_client(stream)
    provider = make_provider(client)

    events = [
        event
        async for event in provider.stream(
            LlmRequest(items=(LlmMessage(role="user", content="危险请求"),))
        )
    ]

    assert [event.text for event in events if isinstance(event, LlmTextDelta)] == [
        "I can't help",
        " with that request.",
    ]


@pytest.mark.anyio
async def test_structured_stream_suppresses_raw_json_deltas() -> None:
    completed = make_response([make_message(json.dumps(VALID_TRAVEL_REQUEST))])
    stream = FakeAsyncStream(
        [
            SimpleNamespace(
                type="response.output_item.added",
                output_index=0,
                item=SimpleNamespace(type="message", phase="final_answer"),
            ),
            SimpleNamespace(
                type="response.output_text.delta",
                output_index=0,
                delta='{"destination":"杭州"}',
            ),
            SimpleNamespace(type="response.completed", response=completed),
        ]
    )
    client, _ = make_client(stream)
    provider = make_provider(client)

    events = [
        event
        async for event in provider.stream(
            LlmRequest(
                items=(LlmMessage(role="user", content="杭州两天"),),
                structured_output=LlmStructuredOutputSpec(
                    name="travel_request",
                    json_schema=TravelRequestDraft.model_json_schema(),
                ),
            )
        )
    ]

    assert not any(isinstance(event, LlmTextDelta) for event in events)
    completed_event = next(
        event for event in events if isinstance(event, LlmModelResponseCompleted)
    )
    assert completed_event.response.structured_output is not None
    assert stream.closed is True


@pytest.mark.anyio
async def test_incomplete_output_preserves_usage() -> None:
    client, _ = make_client(
        make_response(
            [],
            status="incomplete",
            incomplete_reason="max_output_tokens",
        )
    )
    provider = make_provider(client)

    with pytest.raises(LlmOutputTruncatedError) as exc_info:
        await provider.complete(LlmRequest(items=(LlmMessage(role="user", content="生成计划"),)))

    assert exc_info.value.usage == LlmUsage(input_tokens=12, output_tokens=4)


@pytest.mark.anyio
async def test_chat_provider_uses_json_object_for_structured_output() -> None:
    completion = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(VALID_TRAVEL_REQUEST),
                    tool_calls=None,
                ),
                finish_reason="stop",
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=12,
            completion_tokens=4,
            total_tokens=16,
        ),
    )
    create = AsyncMock(return_value=completion)
    provider = OpenAICompatibleProvider(
        cast(
            AsyncOpenAI,
            SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),
        ),
        "test-model",
        max_tokens=1000,
    )

    response = await provider.complete(
        LlmRequest(
            items=(LlmMessage(role="user", content="杭州两天"),),
            structured_output=LlmStructuredOutputSpec(
                name="travel_request",
                json_schema=TravelRequestDraft.model_json_schema(),
            ),
        )
    )

    assert response.structured_output is not None
    assert response.structured_output.data == VALID_TRAVEL_REQUEST
    arguments = get_await_args(create).kwargs
    assert arguments["response_format"] == {"type": "json_object"}
    assert any(
        "JSON Schema" in message["content"]
        for message in arguments["messages"]
        if message["role"] == "system"
    )


def test_non_strict_tool_keeps_schema_unchanged() -> None:
    parameters = {
        "type": "object",
        "properties": {"place": {"type": "string"}},
    }
    tool = ToolDefinition(
        name="search_places",
        description="Search places.",
        parameters=parameters,
        strict=False,
    )

    assert to_sdk_tool(tool)["parameters"] == parameters
    assert to_sdk_tool(tool)["strict"] is False


def test_native_structured_output_is_validated_by_pydantic() -> None:
    response = LlmResponse(
        structured_output=LlmStructuredOutputResult(
            name="travel_request",
            data={"destination": "杭州", "unexpected": "injected"},
        ),
        usage=LlmUsage(input_tokens=1, output_tokens=1),
    )

    with pytest.raises(StructuredOutputError, match="Invalid structured output"):
        parse_structured_output(
            response,
            expected_name="travel_request",
            model_type=TravelRequestDraft,
        )
