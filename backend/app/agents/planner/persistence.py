from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.store.postgres.aio import AsyncPostgresStore

from app.agents.planner.models import (
    CostItem,
    DayPlanDraft,
    ItineraryActivity,
    ItineraryDay,
    RequestAssumption,
    RequirementGateResult,
    TravelPlan,
    TravelRequest,
    TravelRequestDraft,
    ValidationIssue,
)
from app.agents.planner.schemas import DurableTravelPreferences


@dataclass(frozen=True, slots=True)
class PlannerPersistence:
    checkpointer: AsyncPostgresSaver
    store: AsyncPostgresStore


def checkpoint_serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(
        allowed_msgpack_modules=(
            CostItem,
            DayPlanDraft,
            DurableTravelPreferences,
            ItineraryActivity,
            ItineraryDay,
            RequirementGateResult,
            RequestAssumption,
            TravelPlan,
            TravelRequest,
            TravelRequestDraft,
            ValidationIssue,
        )
    )


def normalize_postgres_dsn(database_url: str) -> str:
    return database_url.replace(
        "postgresql+psycopg_async://",
        "postgresql://",
        1,
    )


@asynccontextmanager
async def create_planner_persistence(
    database_url: str,
) -> AsyncGenerator[PlannerPersistence, None]:
    dsn = normalize_postgres_dsn(database_url)

    async with (
        AsyncPostgresSaver.from_conn_string(
            dsn,
            serde=checkpoint_serializer(),
        ) as checkpointer,
        AsyncPostgresStore.from_conn_string(dsn) as store,
    ):
        await checkpointer.setup()
        await store.setup()
        yield PlannerPersistence(checkpointer=checkpointer, store=store)
