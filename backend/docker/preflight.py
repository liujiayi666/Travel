from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def main() -> int:
    try:
        from app.core.config import settings
        from app.infrastructure.mcp.client import build_mcp_config

        mcp_config = build_mcp_config(settings)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Runtime configuration is invalid: {exc}", file=sys.stderr)
        return 1

    print(
        "Runtime configuration valid: "
        f"provider={settings.llm_provider}, "
        f"mcp_servers={len(mcp_config['mcpServers'])}"
    )
    return 0


raise SystemExit(main())
