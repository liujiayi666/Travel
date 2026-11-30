from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from app.agent.errors import AgentToolCallLimitError
from app.agent.exception_handler import install_agent_error_handler


def test_agent_tool_call_limit_maps_to_stable_response() -> None:
    app = FastAPI()
    install_agent_error_handler(app)

    @app.get("/fail")
    async def fail() -> None:
        raise AgentToolCallLimitError(
            max_tool_calls=2,
            actual_tool_calls=3,
        )

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/fail")

    assert response.status_code == status.HTTP_502_BAD_GATEWAY
    assert response.json() == {
        "code": "agent_tool_call_limit",
        "detail": "The agent requested too many tools in one step.",
    }
