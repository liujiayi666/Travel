import time
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI

from app.agent.tools.dependencies import create_tool_runtime
from app.api.router import register_routers
from app.core.config import settings
from app.core.db import check_database
from app.core.exception_handler import register_exception_handlers
from app.core.langsmith import configure_langsmith
from app.llm.dependencies import create_llm_runtime
from app.llm_langchain.factory import create_chat_runtime
from app.planner.config import planner_settings
from app.planner.graph import build_travel_planner_graph
from app.planner.persistence import create_planner_persistence


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncExitStack() as stack:
        langsmith_runtime = configure_langsmith(settings)
        stack.push_async_callback(langsmith_runtime.aclose)

        llm_runtime = create_llm_runtime()
        if llm_runtime is not None:
            stack.push_async_callback(llm_runtime.client.close)

        langchain_runtime = (
            await create_chat_runtime() if settings.llm_provider in {"deepseek", "glm"} else None
        )
        planner_graph = None
        planner_store = None

        if langchain_runtime is not None:
            stack.push_async_callback(langchain_runtime.aclose)
            planner_settings.validate_provider_output_limit(langchain_runtime.max_output_tokens)

            persistence = await stack.enter_async_context(
                create_planner_persistence(settings.database_url)
            )
            planner_store = persistence.store
            planner_graph = build_travel_planner_graph(
                checkpointer=persistence.checkpointer,
                store=planner_store,
            )

        app.state.langchain_runtime = langchain_runtime
        app.state.langsmith_runtime = langsmith_runtime
        app.state.travel_planner_graph = planner_graph
        app.state.planner_store = planner_store

        tool_runtime = await create_tool_runtime()
        stack.push_async_callback(tool_runtime.client.aclose)
        stack.push_async_callback(tool_runtime.mcp_manager.aclose)

        app.state.llm_runtime = llm_runtime
        app.state.tool_runtime = tool_runtime
        if llm_runtime is not None:
            app.state.llm_provider = llm_runtime.provider
            app.state.llm_client = llm_runtime.client

        yield


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.llm_runtime = None
    app.state.llm_provider = None
    app.state.llm_client = None
    app.state.langchain_runtime = None
    app.state.langsmith_runtime = None
    app.state.travel_planner_graph = None
    app.state.planner_store = None
    app.state.tool_runtime = None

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
