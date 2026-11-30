import os

from server import server

if __name__ == "__main__":
    port = int(os.environ.get("MCP_HTTP_PORT", "8765"))

    server.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=port,
        streamable_http_path="/mcp",
        stateless_http=True,
        max_request_body_size=1_048_576,
        max_sessions=32,
        session_idle_timeout=60,
    )
