from pydantic import BaseModel, ValidationError

from app.agent.contracts import ToolDefinition
from app.llm.contracts import LlmResponse
from app.planner.models import TravelRequestDraft

SUBMIT_TRAVEL_REQUEST = ToolDefinition(
    name="submit_travel_request",
    description=(
        "Submit the structured travel requirements extracted from the "
        "conversation. Do not invent values that the user did not provide. "
        "Mark destination_ambiguous when the primary destination is unclear."
    ),
    parameters=TravelRequestDraft.model_json_schema(),
)


class StructuredOutputError(RuntimeError):
    code = "structured_output_invalid"


def parse_structured_tool_call[ModelT: BaseModel](
    response: LlmResponse,
    *,
    expected_tool_name: str,
    model_type: type[ModelT],
) -> ModelT:
    # Structured output is one submission, not a multi-tool execution batch.
    if response.message is not None or len(response.tool_calls) != 1:
        raise StructuredOutputError("Expected exactly one structured tool call")

    call = response.tool_calls[0]
    if call.name != expected_tool_name:
        raise StructuredOutputError(f"Expected tool {expected_tool_name}, received {call.name}")

    try:
        return model_type.model_validate(call.arguments)
    except ValidationError as exc:
        raise StructuredOutputError(f"Invalid arguments for tool {expected_tool_name}") from exc


def parse_travel_request_draft(response: LlmResponse) -> TravelRequestDraft:
    return parse_structured_tool_call(
        response,
        expected_tool_name=SUBMIT_TRAVEL_REQUEST.name,
        model_type=TravelRequestDraft,
    )
