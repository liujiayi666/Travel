import os

import uvicorn
from starlette.datastructures import Headers
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send
from travel_places_mcp import server


class StaticBearerAuthMiddleware:
    def __init__(self, app: ASGIApp, expected_token: str) -> None:
        self._app = app
        self._expected_token = f"Bearer {expected_token}"

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] == "http":
            authorization = Headers(scope=scope).get("authorization")
            if authorization != self._expected_token:
                response = JSONResponse(
                    {"error": "invalid_token"},
                    status_code=401,
                )
                await response(scope, receive, send)
                return

        await self._app(scope, receive, send)


class StaticRedirectMiddleware:
    def __init__(self, app: ASGIApp, target: str) -> None:
        self._app = app
        self._target = target

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] == "http":
            response = Response(
                status_code=307,
                headers={"location": self._target},
            )
            await response(scope, receive, send)
            return

        await self._app(scope, receive, send)


if __name__ == "__main__":
    port = int(os.environ.get("MCP_HTTP_PORT", "8765"))
    expected_token = os.environ.get("MCP_HTTP_TOKEN")
    redirect_target = os.environ.get("MCP_HTTP_REDIRECT_TO")

    app: ASGIApp = server.streamable_http_app(
        host="127.0.0.1",
        streamable_http_path="/mcp",
        stateless_http=True,
        max_request_body_size=1_048_576,
        max_sessions=32,
        session_idle_timeout=60,
    )
    if expected_token is not None:
        app = StaticBearerAuthMiddleware(app, expected_token)
    if redirect_target is not None:
        app = StaticRedirectMiddleware(app, redirect_target)

    uvicorn.run(app, host="127.0.0.1", port=port)
