from pydantic import BaseModel, ValidationError

from app.llm.contracts import LlmResponse, LlmStructuredOutputSpec
from app.planner.models import DayPlanDraft, TravelRequestDraft

TRAVEL_REQUEST_OUTPUT = LlmStructuredOutputSpec(
    name="travel_request",
    description="Validated input fields for one travel planning request.",
    json_schema=TravelRequestDraft.model_json_schema(),
)

DAY_PLAN_OUTPUT = LlmStructuredOutputSpec(
    name="day_plan",
    description="One itinerary day with activities and estimated cost items.",
    json_schema=DayPlanDraft.model_json_schema(),
)


class StructuredOutputError(RuntimeError):
    code = "structured_output_invalid"


def parse_structured_output[ModelT: BaseModel](
    response: LlmResponse,
    *,
    expected_name: str,
    model_type: type[ModelT],
) -> ModelT:
    if response.structured_output is None:
        raise StructuredOutputError(f"Expected structured output {expected_name}")

    result = response.structured_output
    if result.name != expected_name:
        raise StructuredOutputError(
            f"Expected structured output {expected_name}, received {result.name}"
        )

    try:
        return model_type.model_validate(result.data)
    except ValidationError as exc:
        raise StructuredOutputError(f"Invalid structured output for {expected_name}") from exc


def parse_travel_request_draft(response: LlmResponse) -> TravelRequestDraft:
    return parse_structured_output(
        response,
        expected_name=TRAVEL_REQUEST_OUTPUT.name,
        model_type=TravelRequestDraft,
    )


def parse_day_plan_draft(response: LlmResponse) -> DayPlanDraft:
    return parse_structured_output(
        response,
        expected_name=DAY_PLAN_OUTPUT.name,
        model_type=DayPlanDraft,
    )
