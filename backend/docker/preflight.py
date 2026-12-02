from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def main() -> int:
    try:
        from app.agent.tools.dependencies import create_mcp_server_configs
        from app.core.config import settings

        servers = create_mcp_server_configs(app_settings=settings)
    except (OSError, ValueError) as exc:
        print(f"Runtime configuration is invalid: {exc}", file=sys.stderr)
        if "MCP environment variable is not configured" in str(exc):
            print(
                "Add the missing variable to the deployment .env file before redeploying.",
                file=sys.stderr,
            )
        return 1

    print(
        f"Runtime configuration valid: provider={settings.llm_provider}, mcp_servers={len(servers)}"
    )
    return 0


raise SystemExit(main())
