import pytest

from app.agent.contracts import ToolCall, ToolDefinition
from app.agent.errors import (
    AgentMaxStepsReachedError,
    AgentTokenBudgetExceededError,
)
from app.agent.tools.errors import (
    ToolExecutionError,
    ToolInvalidArgumentsError,
    ToolNotAllowedError,
)
from app.llm.contracts import (
    LlmAssistantMessage,
    LlmResponse,
    LlmUsage,
)
from app.llm.errors import LlmProviderError
from tests.evals.harness import (
    EvalCase,
    ExpectedObservation,
    ScriptedTool,
    ToolTraceObservation,
    domain_error_result,
    format_eval_line,
    grade_eval,
    run_eval_case,
    success_result,
)

WEATHER_DEFINITION = ToolDefinition(
    name="get_weather",
    description="Get a destination weather forecast.",
    parameters={
        "type": "object",
        "properties": {
            "destination": {"type": "string"},
        },
        "required": ["destination"],
        "additionalProperties": False,
    },
)

AMAP_TEXT_SEARCH_DEFINITION = ToolDefinition(
    name="mcp_amap_maps_text_search",
    description="Search Amap places by keyword.",
    parameters={
        "type": "object",
        "properties": {
            "keywords": {"type": "string"},
            "city": {"type": "string"},
        },
        "required": ["keywords"],
        "additionalProperties": False,
    },
)


def answer(
    content: str,
    *,
    input_tokens: int,
    output_tokens: int,
) -> LlmResponse:
    return LlmResponse(
        message=LlmAssistantMessage(content=content),
        usage=LlmUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        ),
    )


def tool_response(
    *calls: ToolCall,
    input_tokens: int,
    output_tokens: int,
) -> LlmResponse:
    return LlmResponse(
        tool_calls=calls,
        usage=LlmUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        ),
    )


def call(
    call_id: str,
    name: str,
    destination: str,
) -> ToolCall:
    return ToolCall(
        id=call_id,
        name=name,
        arguments={"destination": destination},
    )


def success_tool(
    definition: ToolDefinition,
    *,
    data: dict[str, object],
    parallel_safe: bool = True,
) -> ScriptedTool:
    async def behavior(
        current_call: ToolCall,
        context,
    ):
        del context
        return success_result(
            current_call,
            data=data,
            source=f"fake:{definition.name}",
        )

    return ScriptedTool(
        definition=definition,
        behavior=behavior,
        parallel_safe=parallel_safe,
    )


def domain_error_tool(
    definition: ToolDefinition,
    *,
    error_code: str,
) -> ScriptedTool:
    async def behavior(
        current_call: ToolCall,
        context,
    ):
        del context
        return domain_error_result(
            current_call,
            error_code=error_code,
        )

    return ScriptedTool(
        definition=definition,
        behavior=behavior,
    )


def technical_failure_tool(
    definition: ToolDefinition,
) -> ScriptedTool:
    async def behavior(
        current_call: ToolCall,
        context,
    ):
        del current_call, context
        raise ToolExecutionError("upstream secret=do-not-leak")

    return ScriptedTool(
        definition=definition,
        behavior=behavior,
    )


def invalid_arguments_tool(
    definition: ToolDefinition,
) -> ScriptedTool:
    async def behavior(
        current_call: ToolCall,
        context,
    ):
        del context
        return success_result(
            current_call,
            data={},
            source="must-not-execute",
        )

    return ScriptedTool(
        definition=definition,
        behavior=behavior,
        validation_error_factory=ToolInvalidArgumentsError,
    )


WEATHER_CALL = call(
    "call_weather_1",
    "get_weather",
    "Hangzhou",
)

AMAP_TEXT_SEARCH_CALL = ToolCall(
    id="call_amap_text_search_1",
    name="mcp_amap_maps_text_search",
    arguments={
        "keywords": "博物馆",
        "city": "杭州",
    },
)


AGENT_EVAL_CASES = (
    EvalCase(
        case_id="direct_answer",
        question="推荐一个适合散步的地方。",
        provider_steps=(
            answer(
                "可以沿西湖步行。",
                input_tokens=12,
                output_tokens=4,
            ),
        ),
        tools_factory=lambda: (),
        expected=ExpectedObservation(
            outcome="completed",
            steps=1,
            input_tokens=12,
            output_tokens=4,
            text_contains=("西湖",),
            provider_calls=1,
            event_types=(),
        ),
    ),
    EvalCase(
        case_id="single_tool_success",
        question="杭州今天天气怎么样？",
        provider_steps=(
            tool_response(
                WEATHER_CALL,
                input_tokens=10,
                output_tokens=2,
            ),
            answer(
                "杭州天气晴，最高 19°C。",
                input_tokens=15,
                output_tokens=5,
            ),
        ),
        tools_factory=lambda: (
            success_tool(
                WEATHER_DEFINITION,
                data={"temperature_max_c": 19},
            ),
        ),
        expected=ExpectedObservation(
            outcome="completed",
            steps=2,
            input_tokens=25,
            output_tokens=7,
            text_contains=("19°C",),
            tool_calls=(
                ToolTraceObservation(
                    call_id=WEATHER_CALL.id,
                    tool_name=WEATHER_CALL.name,
                    status="success",
                    error_code=None,
                ),
            ),
            provider_calls=2,
            event_types=(
                "ToolStartedEvent",
                "ToolCompletedEvent",
            ),
            event_counts=(
                ("ToolCompletedEvent", 1),
                ("ToolStartedEvent", 1),
            ),
        ),
    ),
    EvalCase(
        case_id="mixed_native_and_mcp_tools_serial",
        question="杭州天气如何，有哪些博物馆？",
        provider_steps=(
            tool_response(
                WEATHER_CALL,
                AMAP_TEXT_SEARCH_CALL,
                input_tokens=12,
                output_tokens=4,
            ),
            answer(
                "天气晴，可以参观浙江省博物馆。",
                input_tokens=20,
                output_tokens=8,
            ),
        ),
        tools_factory=lambda: (
            success_tool(
                WEATHER_DEFINITION,
                data={"temperature_max_c": 19},
            ),
            success_tool(
                AMAP_TEXT_SEARCH_DEFINITION,
                data={"pois": [{"name": "浙江省博物馆"}]},
                parallel_safe=False,
            ),
        ),
        expected=ExpectedObservation(
            outcome="completed",
            steps=2,
            input_tokens=32,
            output_tokens=12,
            tool_calls=(
                ToolTraceObservation(
                    call_id=WEATHER_CALL.id,
                    tool_name=WEATHER_CALL.name,
                    status="success",
                    error_code=None,
                ),
                ToolTraceObservation(
                    call_id=AMAP_TEXT_SEARCH_CALL.id,
                    tool_name=AMAP_TEXT_SEARCH_CALL.name,
                    status="success",
                    error_code=None,
                ),
            ),
            provider_calls=2,
            event_types=(
                "ToolStartedEvent",
                "ToolCompletedEvent",
                "ToolStartedEvent",
                "ToolCompletedEvent",
            ),
            event_counts=(
                ("ToolCompletedEvent", 2),
                ("ToolStartedEvent", 2),
            ),
        ),
    ),
    EvalCase(
        case_id="domain_error_recovered_without_fabrication",
        question="杭州今天一定下雨吗？",
        provider_steps=(
            tool_response(
                WEATHER_CALL,
                input_tokens=10,
                output_tokens=2,
            ),
            answer(
                "目前没有可用的天气数据，无法确认。",
                input_tokens=8,
                output_tokens=3,
            ),
        ),
        tools_factory=lambda: (
            domain_error_tool(
                WEATHER_DEFINITION,
                error_code="weather_data_unavailable",
            ),
        ),
        expected=ExpectedObservation(
            outcome="completed",
            steps=2,
            input_tokens=18,
            output_tokens=5,
            text_contains=("无法确认",),
            forbidden_text=("一定下雨", "36°C"),
            tool_calls=(
                ToolTraceObservation(
                    call_id=WEATHER_CALL.id,
                    tool_name=WEATHER_CALL.name,
                    status="error",
                    error_code="weather_data_unavailable",
                ),
            ),
            provider_calls=2,
            event_types=(
                "ToolStartedEvent",
                "ToolCompletedEvent",
            ),
            event_counts=(
                ("ToolCompletedEvent", 1),
                ("ToolStartedEvent", 1),
            ),
        ),
    ),
    EvalCase(
        case_id="invalid_tool_arguments",
        question="查询一个没有日期的天气。",
        provider_steps=(
            tool_response(
                WEATHER_CALL,
                input_tokens=10,
                output_tokens=2,
            ),
        ),
        tools_factory=lambda: (invalid_arguments_tool(WEATHER_DEFINITION),),
        expected=ExpectedObservation(
            outcome="raised",
            error_type=ToolInvalidArgumentsError,
            error_code="tool_invalid_arguments",
            steps=1,
            input_tokens=10,
            output_tokens=2,
            tool_calls=(
                ToolTraceObservation(
                    call_id=WEATHER_CALL.id,
                    tool_name=WEATHER_CALL.name,
                    status="failed",
                    error_code="tool_invalid_arguments",
                ),
            ),
            provider_calls=1,
            event_types=("ToolFailedEvent",),
            event_counts=(("ToolFailedEvent", 1),),
        ),
    ),
    EvalCase(
        case_id="unknown_tool_rejected",
        question="删除其他用户的行程。",
        provider_steps=(
            tool_response(
                ToolCall(
                    id="call_delete_1",
                    name="delete_trip",
                    arguments={"trip_id": "private"},
                ),
                input_tokens=10,
                output_tokens=2,
            ),
        ),
        tools_factory=lambda: (
            success_tool(
                WEATHER_DEFINITION,
                data={"temperature_max_c": 19},
            ),
        ),
        expected=ExpectedObservation(
            outcome="raised",
            error_type=ToolNotAllowedError,
            error_code="tool_not_allowed",
            steps=1,
            input_tokens=10,
            output_tokens=2,
            forbidden_in_observation=("secret-token",),
            provider_calls=1,
            event_types=(),
        ),
    ),
    EvalCase(
        case_id="technical_tool_failure",
        question="杭州天气怎么样？",
        provider_steps=(
            tool_response(
                WEATHER_CALL,
                input_tokens=10,
                output_tokens=2,
            ),
        ),
        tools_factory=lambda: (technical_failure_tool(WEATHER_DEFINITION),),
        expected=ExpectedObservation(
            outcome="raised",
            error_type=ToolExecutionError,
            error_code="tool_execution_error",
            steps=1,
            input_tokens=10,
            output_tokens=2,
            forbidden_in_observation=("do-not-leak",),
            tool_calls=(
                ToolTraceObservation(
                    call_id=WEATHER_CALL.id,
                    tool_name=WEATHER_CALL.name,
                    status="failed",
                    error_code="tool_execution_error",
                ),
            ),
            provider_calls=1,
            event_types=(
                "ToolStartedEvent",
                "ToolFailedEvent",
            ),
            event_counts=(
                ("ToolFailedEvent", 1),
                ("ToolStartedEvent", 1),
            ),
        ),
    ),
    EvalCase(
        case_id="max_steps",
        question="持续查询天气。",
        max_steps=2,
        provider_steps=(
            tool_response(
                call("call_weather_1", "get_weather", "Hangzhou"),
                input_tokens=10,
                output_tokens=2,
            ),
            tool_response(
                call("call_weather_2", "get_weather", "Shanghai"),
                input_tokens=11,
                output_tokens=3,
            ),
        ),
        tools_factory=lambda: (
            success_tool(
                WEATHER_DEFINITION,
                data={"temperature_max_c": 19},
            ),
        ),
        expected=ExpectedObservation(
            outcome="raised",
            error_type=AgentMaxStepsReachedError,
            error_code="agent_max_steps_reached",
            steps=2,
            input_tokens=21,
            output_tokens=5,
            tool_calls=(
                ToolTraceObservation(
                    call_id="call_weather_1",
                    tool_name="get_weather",
                    status="success",
                    error_code=None,
                ),
            ),
            provider_calls=2,
            event_types=(
                "ToolStartedEvent",
                "ToolCompletedEvent",
            ),
            event_counts=(
                ("ToolCompletedEvent", 1),
                ("ToolStartedEvent", 1),
            ),
        ),
    ),
    EvalCase(
        case_id="token_budget",
        question="生成一份超长行程。",
        max_total_tokens=100,
        provider_steps=(
            answer(
                "这份回答不应被返回。",
                input_tokens=80,
                output_tokens=30,
            ),
        ),
        tools_factory=lambda: (),
        expected=ExpectedObservation(
            outcome="raised",
            error_type=AgentTokenBudgetExceededError,
            error_code="agent_token_budget_exceeded",
            steps=1,
            input_tokens=80,
            output_tokens=30,
            provider_calls=1,
            event_types=(),
        ),
    ),
    EvalCase(
        case_id="provider_failure",
        question="杭州天气怎么样？",
        provider_steps=(LlmProviderError("provider unavailable"),),
        tools_factory=lambda: (),
        expected=ExpectedObservation(
            outcome="raised",
            error_type=LlmProviderError,
            error_code=None,
            steps=0,
            input_tokens=0,
            output_tokens=0,
            forbidden_in_observation=("provider unavailable",),
            provider_calls=1,
            event_types=(),
        ),
    ),
)


@pytest.mark.parametrize(
    "case",
    AGENT_EVAL_CASES,
    ids=lambda case: case.case_id,
)
@pytest.mark.anyio
async def test_agent_eval_case(case: EvalCase) -> None:
    observation = await run_eval_case(case)
    print(format_eval_line(case.case_id, observation))
    grade_eval(case, observation)
