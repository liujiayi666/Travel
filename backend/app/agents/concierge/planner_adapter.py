import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from typing import Literal, Protocol, Self, cast

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph
from pydantic import Field, model_validator

from app.agents.planner.config import PlannerSettings
from app.agents.planner.context import PlannerContext
from app.agents.planner.graph import build_travel_planner_graph
from app.agents.planner.models import (
    DomainModel,
    RequestAssumption,
    RequirementGateResult,
    TravelPlan,
    TravelRequest,
    ValidationIssue,
)
from app.agents.planner.state import TravelState
from app.agents.trace import AgentRunTrace
from app.llm_langchain.factory import LangChainProvider

PlannerOutcomeStatus = Literal[
    "completed",
    "completed_with_warnings",
    "needs_clarification",
]


PlannerGraph = CompiledStateGraph[
    TravelState,
    PlannerContext,
    TravelState,
    TravelState,
]


@lru_cache(maxsize=1)
def get_concierge_planner_graph() -> PlannerGraph:
    """Return a stateless Planner graph for Concierge delegation."""
    return cast(
        PlannerGraph,
        build_travel_planner_graph(),
    )


@dataclass(frozen=True, slots=True)
class PlannerRequest:
    user_message: str
    history: tuple[BaseMessage, ...] = ()
    budget_override: Decimal | None = None  # 只能由 Concierge 根据用户确认结果设置。
    prioritize_low_cost: bool = False  # 表示用户选择保持预算，让 Planner 优先降低成本。


class BudgetConflict(DomainModel):
    budget: Decimal = Field(gt=0)  # 用户预算
    currency: str = Field(
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )  # 币种
    estimated_total: Decimal = Field(ge=0)  # 当前方案估算
    over_by: Decimal = Field(gt=0)  # 超出金额


BudgetDecisionAction = Literal[
    "raise_budget",  # 提高预算
    "keep_budget",  # 保持预算，重新规划低成本方案
    "cancel",  # 取消本次生成
]


class BudgetDecision(DomainModel):
    action: BudgetDecisionAction
    new_budget: Decimal | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_action_fields(self) -> Self:
        if self.action == "raise_budget" and self.new_budget is None:
            raise ValueError("raise_budget requires new_budget")

        if self.action != "raise_budget" and self.new_budget is not None:
            raise ValueError("new_budget is only valid for raise_budget")

        return self


class PlannerOutcome(DomainModel):
    status: PlannerOutcomeStatus
    message: str = Field(min_length=1, max_length=20_000)
    plan: TravelPlan | None = None
    request: TravelRequest | None = None
    assumptions: tuple[RequestAssumption, ...] = ()
    warnings: tuple[ValidationIssue, ...] = ()
    budget_conflict: BudgetConflict | None = None


class PlannerRunner(Protocol):
    async def run(self, request: PlannerRequest) -> PlannerOutcome: ...


def planner_request_from_messages(
    messages: list[BaseMessage],
) -> PlannerRequest:
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if not isinstance(message, HumanMessage):
            continue

        content = message.content
        if not isinstance(content, str) or not content.strip():
            raise ValueError("A non-empty user message is required")
        return PlannerRequest(
            user_message=content.strip(),
            history=tuple(messages[:index]),
        )
    raise ValueError("A non-empty user message is required")


def _dedupe_issues(
    issues: tuple[ValidationIssue, ...],
) -> tuple[ValidationIssue, ...]:
    return tuple({(issue.code, issue.message): issue for issue in issues}.values())


def _map_planner_outcome(
    state: TravelState,
) -> PlannerOutcome:
    final_message = state.get("final_message")
    if not isinstance(final_message, str) or not final_message.strip():
        raise RuntimeError("Planner graph completed without a final message")
    if not state.get("is_travel_planning"):
        return PlannerOutcome(
            status="completed",
            message=final_message,
        )
    requirements = state.get("requirements")
    if not isinstance(requirements, RequirementGateResult):
        raise TypeError("Planner graph completed without requirement results")

    plan = state.get("plan")
    if plan is not None and not isinstance(plan, TravelPlan):
        raise RuntimeError("Planner graph returned an invalid TravelPlan")

    plan_issues = state.get("plan_issues") or ()
    if not isinstance(plan_issues, tuple) or not all(
        isinstance(issue, ValidationIssue) for issue in plan_issues
    ):
        raise TypeError("Planner graph returned invalid plan issues")

    warnings = _dedupe_issues(
        (
            *requirements.warnings,
            *plan_issues,
        )
    )

    if requirements.status == "needs_clarification":
        return PlannerOutcome(
            status="needs_clarification",
            message=final_message,
            plan=None,
            assumptions=requirements.assumptions,
            warnings=warnings,
        )

    if requirements.status != "request_ready":
        raise RuntimeError("Planner graph returned an unsupported requirement status")

    if plan is None:
        raise RuntimeError("Planner graph completed without a TravelPlan")

    budget_conflict: BudgetConflict | None = None
    request = requirements.request

    if (
        request is not None
        and request.budget is not None
        and request.currency is not None
        and plan.currency == request.currency
        and plan.estimated_total > request.budget
    ):
        budget_conflict = BudgetConflict(
            budget=request.budget,
            currency=request.currency,
            estimated_total=plan.estimated_total,
            over_by=plan.estimated_total - request.budget,
        )

    return PlannerOutcome(
        status="completed_with_warnings" if warnings else "completed",
        message=final_message,
        plan=plan,
        request=request,
        assumptions=requirements.assumptions,
        warnings=warnings,
        budget_conflict=budget_conflict,
    )


@dataclass(frozen=True, slots=True)
class LangGraphPlannerRunner:
    graph: PlannerGraph
    chat_model: BaseChatModel
    langchain_provider: LangChainProvider
    current_time: datetime
    timezone: str
    trace: AgentRunTrace
    user_id: uuid.UUID
    planner_settings: PlannerSettings = field(default_factory=PlannerSettings)
    max_context_chars: int = 16_000
    max_output_tokens: int = 8192
    max_total_tokens: int = 30_000

    async def run(self, request: PlannerRequest) -> PlannerOutcome:
        if not request.user_message.strip():
            raise ValueError("Planner request requires a non-empty user message")

        context = PlannerContext(
            chat_model=self.chat_model,
            langchain_provider=self.langchain_provider,
            current_time=self.current_time,
            timezone=self.timezone,
            trace=self.trace,
            planner_settings=self.planner_settings,
            user_id=self.user_id,
            max_context_chars=self.max_context_chars,
            max_output_tokens=self.max_output_tokens,
            history=request.history,
            max_total_tokens=self.max_total_tokens,
        )

        initial_state: TravelState = {
            "user_message": request.user_message,
            "history": request.history,
            "budget_override": request.budget_override,
            "prioritize_low_cost": request.prioritize_low_cost,
            "request_draft": None,
            "durable_preferences": None,
            "requirements": None,
            "plan": None,
            "plan_issues": (),
            "final_message": "",
            "is_travel_planning": False,
        }

        raw_state = await self.graph.ainvoke(
            initial_state,
            config={
                "run_name": "travel-concierge-planner",
                "tags": ["travel-concierge", "travel-planner"],
                "metadata": {
                    "user_id": str(self.user_id),
                },
            },
            context=context,
        )

        if not isinstance(raw_state, dict):
            raise TypeError("Planner graph returned an invalid state container")

        return _map_planner_outcome(
            cast(TravelState, raw_state),
        )
