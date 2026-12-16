from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.store.postgres.aio import AsyncPostgresStore


@dataclass(frozen=True, slots=True)
class ConciergePersistence:
    checkpointer: AsyncPostgresSaver
    store: AsyncPostgresStore


def normalize_postgres_dsn(dsn: str) -> str:
    """Normalize a Postgres DSN by removing the SQLAlchemy driver prefix."""
    if dsn.startswith("postgresql+psycopg_async://"):
        return dsn.replace("postgresql+psycopg_async://", "postgresql://", 1)
    return dsn


@asynccontextmanager
async def create_concierge_persistence(
    database_url: str,
) -> AsyncGenerator[ConciergePersistence]:
    dsn = normalize_postgres_dsn(database_url)

    async with (
        AsyncPostgresSaver.from_conn_string(dsn) as checkpointer,
        AsyncPostgresStore.from_conn_string(dsn) as store,
    ):
        await checkpointer.setup()
        await store.setup()
        yield ConciergePersistence(checkpointer=checkpointer, store=store)
