"""Run the MCP tool server: `python -m loss_mit.mcp_server` (normally started by `python -m loss_mit.serve`)."""
from __future__ import annotations

import os
from pathlib import Path

from .server import address, build_app


def main() -> None:
    from loss_mit.serve import ROOT, load_env_file
    env_file = Path(os.environ.get("LOSS_MIT_ENV_FILE", ROOT / ".env"))
    if env_file.exists():
        load_env_file(env_file)
    os.chdir(ROOT)
    host, port = address()
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit(f"the tool server only listens on loopback, not {host}")
    build_app(host=host, port=port).run(transport="streamable-http")


if __name__ == "__main__":
    main()
