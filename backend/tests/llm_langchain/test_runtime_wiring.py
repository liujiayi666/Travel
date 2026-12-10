from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel

import app.main as main_module
from app.core.config import settings


@pytest.fixture(autouse=True)
def stub_planner_persistence(monkeypatch: pytest.MonkeyPatch) -> None:
    @asynccontextmanager
    async def create_fake_persistence(database_url: str):
        del database_url
        yield SimpleNamespace(checkpointer=None, store=None)

    monkeypatch.setattr(
        main_module,
        "create_planner_persistence",
        create_fake_persistence,
    )


class FakeChatRuntime:
    def __init__(self, close_order: list[str], max_output_tokens: int = 8192) -> None:
        self.closed = False
        self.close_order = close_order
        self.max_output_tokens = max_output_tokens
        self.model = FakeListChatModel(responses=["ok"])

    async def aclose(self) -> None:
        self.closed = True
        self.close_order.append("langchain_runtime")


class FakeToolRuntime:
    def __init__(self, close_order: list[str]) -> None:
        self.client = SimpleNamespace(aclose=lambda: _record("tool_client", close_order))
        self.mcp_manager = SimpleNamespace(aclose=lambda: _record("mcp_manager", close_order))


async def _record(label: str, close_order: list[str]) -> None:
    close_order.append(label)


def _patch_base_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main_module, "create_llm_runtime", lambda: None)


def test_lifespan_exposes_and_closes_primary_langchain_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close_order: list[str] = []
    runtime = FakeChatRuntime(close_order)
    tool_runtime = FakeToolRuntime(close_order)

    async def create_fake_chat_runtime():
        return runtime

    async def create_fake_tool_runtime():
        return tool_runtime

    _patch_base_startup(monkeypatch)
    monkeypatch.setattr(
        main_module,
        "create_chat_runtime",
        create_fake_chat_runtime,
    )
    monkeypatch.setattr(
        main_module,
        "create_tool_runtime",
        create_fake_tool_runtime,
    )

    app = main_module.create_app()

    with TestClient(app):
        assert app.state.langchain_runtime is runtime
        assert app.state.tool_runtime is tool_runtime

    assert runtime.closed is True
    assert close_order == ["mcp_manager", "tool_client", "langchain_runtime"]


def test_lifespan_allows_unconfigured_langchain_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tool_runtime = FakeToolRuntime([])

    async def create_no_chat_runtime():
        return None

    async def create_fake_tool_runtime():
        return tool_runtime

    _patch_base_startup(monkeypatch)
    monkeypatch.setattr(
        main_module,
        "create_chat_runtime",
        create_no_chat_runtime,
    )
    monkeypatch.setattr(
        main_module,
        "create_tool_runtime",
        create_fake_tool_runtime,
    )

    app = main_module.create_app()

    with TestClient(app):
        assert app.state.langchain_runtime is None


def test_lifespan_skips_langchain_runtime_for_legacy_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tool_runtime = FakeToolRuntime([])

    async def unexpected_chat_runtime():
        raise AssertionError("LangChain runtime must not be created for Gemini")

    async def create_fake_tool_runtime():
        return tool_runtime

    _patch_base_startup(monkeypatch)
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(main_module, "create_chat_runtime", unexpected_chat_runtime)
    monkeypatch.setattr(
        main_module,
        "create_tool_runtime",
        create_fake_tool_runtime,
    )

    app = main_module.create_app()

    with TestClient(app):
        assert app.state.langchain_runtime is None


def test_lifespan_closes_runtime_when_planner_budget_exceeds_provider_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close_order: list[str] = []
    runtime = FakeChatRuntime(close_order, max_output_tokens=1000)

    async def create_fake_chat_runtime():
        return runtime

    _patch_base_startup(monkeypatch)
    monkeypatch.setattr(settings, "llm_provider", "deepseek")
    monkeypatch.setattr(
        main_module,
        "create_chat_runtime",
        create_fake_chat_runtime,
    )

    app = main_module.create_app()

    with (
        pytest.raises(ValueError, match="at least 1024"),
        TestClient(app),
    ):
        pass

    assert runtime.closed is True


def test_lifespan_closes_langchain_runtime_when_tool_startup_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close_order: list[str] = []
    runtime = FakeChatRuntime(close_order)

    async def create_fake_chat_runtime():
        return runtime

    async def fail_tool_runtime():
        raise RuntimeError("tool startup failed")

    _patch_base_startup(monkeypatch)
    monkeypatch.setattr(
        main_module,
        "create_chat_runtime",
        create_fake_chat_runtime,
    )
    monkeypatch.setattr(main_module, "create_tool_runtime", fail_tool_runtime)

    app = main_module.create_app()

    with (
        pytest.raises(RuntimeError, match="tool startup failed"),
        TestClient(app),
    ):
        pass

    assert runtime.closed is True
