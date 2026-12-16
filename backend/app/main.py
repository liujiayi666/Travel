import time
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI

from app.agents.concierge.graph import build_concierge_graph
from app.agents.concierge.persistence import create_concierge_persistence
from app.agents.planner.config import planner_settings
from app.agents.planner.graph import build_travel_planner_graph
from app.agents.planner.persistence import create_planner_persistence
from app.agents.run_registry import RunRegistry
from app.api.router import register_routers
from app.core.config import settings
from app.core.db import check_database
from app.core.exception_handler import register_exception_handlers
from app.core.langsmith import configure_langsmith
from app.llm_langchain.factory import create_chat_runtime
from app.tools.dependencies import create_travel_tool_runtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncExitStack() as stack:
        langsmith_runtime = configure_langsmith(settings)
        stack.push_async_callback(langsmith_runtime.aclose)

        langchain_runtime = await create_chat_runtime()
        if langchain_runtime is not None:
            stack.push_async_callback(langchain_runtime.aclose)
        tool_runtime = await create_travel_tool_runtime()
        stack.push_async_callback(tool_runtime.http_client.aclose)
        planner_graph = None
        planner_store = None
        concierge_graph = None
        concierge_store = None

        if langchain_runtime is not None:
            planner_settings.validate_provider_output_limit(langchain_runtime.max_output_tokens)

            persistence = await stack.enter_async_context(
                create_planner_persistence(settings.database_url)
            )
            planner_store = persistence.store
            planner_graph = build_travel_planner_graph(
                checkpointer=persistence.checkpointer,
                store=planner_store,
            )

            concierge_persistence = await stack.enter_async_context(
                create_concierge_persistence(settings.database_url)
            )
            concierge_store = concierge_persistence.store
            concierge_graph = build_concierge_graph(
                checkpointer=concierge_persistence.checkpointer,
                store=concierge_store,
            )

        app.state.langchain_runtime = langchain_runtime
        app.state.langsmith_runtime = langsmith_runtime
        app.state.travel_planner_graph = planner_graph
        app.state.planner_store = planner_store
        app.state.concierge_graph = concierge_graph
        app.state.concierge_store = concierge_store

        app.state.tool_runtime = tool_runtime
        app.state.concierge_places_provider = tool_runtime.places_provider
        app.state.concierge_weather_provider = tool_runtime.weather_provider
        app.state.concierge_mcp_tools = tool_runtime.mcp_tools

        yield


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.langchain_runtime = None
    app.state.langsmith_runtime = None
    app.state.travel_planner_graph = None
    app.state.planner_store = None
    app.state.tool_runtime = None
    app.state.concierge_graph = None
    app.state.concierge_store = None
    app.state.concierge_places_provider = None
    app.state.concierge_weather_provider = None
    app.state.concierge_mcp_tools = ()
    app.state.run_registry = RunRegistry()

    register_exception_handlers(app)
    register_routers(app)

    @app.get("/healthz")
    @app.get("/api/healthz")
    async def healthz() -> dict:
        database = await check_database()
        return {
            "status": "ok" if database == "connected" else "degraded",
            "database": database,
            "time": time.time(),
        }

    return app


app = create_app()
