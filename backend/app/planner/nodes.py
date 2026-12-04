from langchain_protocol import TypedDict
from langgraph.runtime import Runtime

from app.llm.contracts import LlmMessage, LlmRequest
from app.planner.context import PlannerContext
from app.planner.models import (
    RequirementGateResult,
    TravelRequestDraft,
)
from app.planner.state import TravelState
from app.planner.structured import SUBMIT_TRAVEL_REQUEST, parse_travel_request_draft
from app.planner.validation import evaluate_travel_request

ANALYSIS_SYSTEM_PROMPT = (
    "You extract structured travel requirements from the conversation. "
    "Return exactly one submit_travel_request tool call. "
    "Do not invent a destination, budget, dates, traveler count, preferences, "
    "or other values that were not provided or clearly implied. "
    "If multiple destinations are requested or the primary destination is "
    "unclear, set destination to null and destination_ambiguous to true. "
    "Preserve the user's explicit values exactly when they are unambiguous. "
    "Do not generate an itinerary or factual travel recommendations."
)


class AnalyzeRequirementsUpdate(TypedDict):
    request_draft: TravelRequestDraft


# analyze_requirements
# - 做什么：调用 Provider，把当前消息和历史转换成 TravelRequestDraft。
# - 何时调用：Graph 从 START 进入的第一个节点。
# - 输入：当前 State + Runtime Context。
# - 输出：只返回 {"draft": ...} 的部分 State 更新。
# - 为什么把当前时间放进 system message：相对日期需要服务端可信时间。
# - 为什么只提供一个 Tool Definition：这一步只允许需求提取，模型不能提前调用行程或 Research 工具。
# - 为什么先记录 usage 再解析：Provider 已经产生了 token 成本，即使结构化输出非法也必须可观测。
# - 为什么误差直接抛出：G1 尚无修复策略；结构化输出错误必须 fail closed。
async def analyze_requirements(
    state: TravelState,
    runtime: Runtime[PlannerContext],
) -> AnalyzeRequirementsUpdate:
    context = runtime.context
    if context is None:
        raise RuntimeError("Planner runtime context is required")

    current = LlmMessage(role="user", content=state["user_message"])

    system = LlmMessage(
        role="system",
        content=(
            f"{ANALYSIS_SYSTEM_PROMPT}\n\n"
            f"Trusted current time: {context.current_time.isoformat()}.\n"
            f"Application timezone: {context.timezone}."
        ),
    )

    response = await context.provider.complete(
        LlmRequest(
            messages=(system, *context.history, current),
            tools=(SUBMIT_TRAVEL_REQUEST,),
        )
    )

    context.trace.record_model_response(step=1, usage=response.usage)
    draft = parse_travel_request_draft(response)

    return {"request_draft": draft}


class ValidateRequirementsUpdate(TypedDict):
    requirements: RequirementGateResult


def validate_requirements(
    state: TravelState,
    runtime: Runtime[PlannerContext],
) -> ValidateRequirementsUpdate:
    context = runtime.context
    if context is None:
        raise RuntimeError("Planner runtime context is required")

    draft = state.get("request_draft")
    if draft is None:
        raise RuntimeError("validate_requirements requires request_draft")

    result = evaluate_travel_request(draft, context.planner_settings)

    return {"requirements": result}
