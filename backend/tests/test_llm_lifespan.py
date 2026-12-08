from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.llm.contracts import LlmAssistantMessage, LlmRequest, LlmResponse, LlmUsage


@pytest.fixture(autouse=True)
def stub_langchain_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    async def create_no_chat_runtime():
        return None

    monkeypatch.setattr(
        main_module,
        "create_chat_runtime",
        create_no_chat_runtime,
    )


class FakeProvider:
    model = "test-model"

    async def complete(self, request: LlmRequest) -> LlmResponse:
        return LlmResponse(
            message=LlmAssistantMessage(role="assistant", content="ok"),
            usage=LlmUsage(input_tokens=1, output_tokens=1),
        )


class FakeClient:
    def __init__(
        self,
        *,
        label: str = "client",
        close_order: list[str] | None = None,
    ) -> None:
        self.closed = False
        self.label = label
        self.close_order = close_order

    async def close(self) -> None:
        self.closed = True
        if self.close_order is not None:
            self.close_order.append(self.label)


class FakeToolClient(FakeClient):
    async def aclose(self) -> None:
        self.closed = True
        if self.close_order is not None:
            self.close_order.append(self.label)


class FakeMcpManager:
    def __init__(self, close_order: list[str] | None = None) -> None:
        self.closed = False
        self.close_order = close_order

    async def aclose(self) -> None:
        self.closed = True
        if self.close_order is not None:
            self.close_order.append("mcp_manager")


class FakeToolRuntime:
    def __init__(self, close_order: list[str] | None = None) -> None:
        self.registry = object()
        self.client = FakeToolClient(
            label="tool_client",
            close_order=close_order,
        )
        self.mcp_manager = FakeMcpManager(close_order=close_order)


def test_lifespan_exposes_and_closes_llm_runtime(
    monkeypatch,
) -> None:
    provider = FakeProvider()
    close_order: list[str] = []
    client = FakeClient(label="llm_client", close_order=close_order)
    runtime = SimpleNamespace(provider=provider, client=client)
    tool_runtime = FakeToolRuntime(close_order=close_order)
    monkeypatch.setattr(main_module, "create_llm_runtime", lambda: runtime)

    async def create_fake_tool_runtime():
        return tool_runtime

    monkeypatch.setattr(main_module, "create_tool_runtime", create_fake_tool_runtime)

    app = main_module.create_app()

    with TestClient(app):
        assert app.state.llm_runtime is runtime
        assert app.state.llm_provider is provider
        assert app.state.llm_client is client
        assert app.state.tool_runtime is tool_runtime

    assert client.closed is True
    assert tool_runtime.client.closed is True
    assert tool_runtime.mcp_manager.closed is True
    assert close_order == ["mcp_manager", "tool_client", "llm_client"]


def test_lifespan_closes_llm_client_when_tool_runtime_startup_fails(
    monkeypatch,
) -> None:
    client = FakeClient()
    runtime = SimpleNamespace(provider=FakeProvider(), client=client)
    monkeypatch.setattr(main_module, "create_llm_runtime", lambda: runtime)

    async def fail_to_create_tool_runtime():
        raise RuntimeError("MCP startup failed")

    monkeypatch.setattr(
        main_module,
        "create_tool_runtime",
        fail_to_create_tool_runtime,
    )

    app = main_module.create_app()

    with pytest.raises(RuntimeError, match="MCP startup failed"), TestClient(app):
        pass

    assert client.closed is True
