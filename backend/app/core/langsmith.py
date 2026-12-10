import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from langsmith import Client, configure

from app.core.config import Settings

logger = logging.getLogger(__name__)


def _log_tracing_error(exc: Exception) -> None:
    logger.warning(
        "langsmith.ingestion_failed",
        extra={
            "error_type": type(exc).__name__,
            "error": str(exc)[:500],
        },
    )


@dataclass(slots=True)
class LangSmithRuntime:
    client: Client | None
    enabled: bool
    project: str | None

    async def aclose(self) -> None:
        try:
            if self.client is not None:
                await asyncio.to_thread(self.client.flush)
                await asyncio.to_thread(self.client.close)
        finally:
            configure(
                client=None,
                enabled=False,
                project_name=None,
                tags=None,
                metadata=None,
            )


def configure_langsmith(settings: Settings) -> LangSmithRuntime:
    if not settings.langsmith_tracing:
        configure(client=None, enabled=False, project_name=None, tags=None, metadata=None)
        logger.info("langsmith.disabled")
        return LangSmithRuntime(client=None, enabled=False, project=None)

    if not settings.has_langsmith_api_key or settings.langsmith_api_key is None:
        raise ValueError("LANGSMITH_API_KEY is required when LANGSMITH_TRACING=true")

    client_options: dict[str, Any] = {
        "api_url": settings.langsmith_endpoint,
        "api_key": settings.langsmith_api_key.get_secret_value(),
        "tracing_error_callback": _log_tracing_error,
    }
    if settings.langsmith_workspace_id:
        client_options["workspace_id"] = settings.langsmith_workspace_id
    client = Client(**client_options)
    configure(
        client=client,
        enabled=True,
        project_name=settings.langsmith_project,
        tags=["travel-copilot", "planner"],
        metadata={
            "app_env": settings.app_env,
            "provider": settings.llm_provider,
        },
    )
    logger.info(
        "langsmith.enabled",
        extra={
            "project": settings.langsmith_project,
            "endpoint": settings.langsmith_endpoint,
            "api_key_configured": True,
        },
    )
    return LangSmithRuntime(
        client=client,
        enabled=True,
        project=settings.langsmith_project,
    )
