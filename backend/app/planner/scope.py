from langchain_core.messages import HumanMessage, SystemMessage

from app.llm_langchain.factory import structured_output_config
from app.llm_langchain.results import (
    require_structured_output,
    require_usage,
    translate_provider_errors,
)
from app.planner.context import PlannerContext
from app.planner.models import PlannerScopeDecision
from app.planner.node_profiles import (
    build_planner_system_content,
    planner_node_profile,
)


async def classify_planner_scope(
    context: PlannerContext,
    *,
    user_message: str,
) -> PlannerScopeDecision:
    profile = planner_node_profile("classify_scope", context.planner_settings)
    strategy = structured_output_config(context.langchain_provider)
    system_content = build_planner_system_content(
        "classify_scope",
        context.planner_settings,
        current_time=context.current_time,
        timezone=context.timezone,
        provider=context.langchain_provider,
    )
    structured_model = context.chat_model.with_structured_output(
        PlannerScopeDecision,
        method=strategy.method,
        strict=strategy.strict,
        include_raw=True,
    )

    with translate_provider_errors():
        payload = await structured_model.ainvoke(
            [
                SystemMessage(content=system_content),
                *context.history,
                HumanMessage(content=user_message),
            ],
            max_tokens=profile.max_output_tokens,
            temperature=profile.temperature,
        )

    decision, raw_message = require_structured_output(
        payload,
        model_type=PlannerScopeDecision,
    )
    context.record_langchain_response(
        node="classify_scope",
        usage=require_usage(raw_message),
    )
    return decision
