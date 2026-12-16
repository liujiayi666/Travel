from app.agents.trace import AgentRunTrace
from app.llm_langchain.usage import LlmUsage


def test_trace_allocates_model_response_steps_and_accumulates_usage() -> None:
    trace = AgentRunTrace()

    first_step = trace.record_model_response(
        node="analyze_requirements",
        usage=LlmUsage(input_tokens=20, output_tokens=10),
    )
    second_step = trace.record_model_response(
        node="generate_itinerary",
        usage=LlmUsage(input_tokens=80, output_tokens=40),
    )
    third_step = trace.record_model_response(
        node="generate_itinerary",
        usage=LlmUsage(input_tokens=50, output_tokens=25),
    )

    assert first_step == 1
    assert second_step == 2
    assert third_step == 3
    assert trace.steps == 3
    assert trace.usage == LlmUsage(input_tokens=150, output_tokens=75)
    assert [(item.step, item.node) for item in trace.model_responses] == [
        (1, "analyze_requirements"),
        (2, "generate_itinerary"),
        (3, "generate_itinerary"),
    ]
