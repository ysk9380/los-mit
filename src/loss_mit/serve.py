"""Start the API: `python -m loss_mit.serve`. Reads settings from the `.env` file in the project folder.

A value already set in the real environment wins over the file, so a one-off override still works:
`LOSS_MIT_PORT=8010 python -m loss_mit.serve`. Only this entry point reads `.env`; the tests and the library never do.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def parse_env_file(text: str) -> dict[str, str]:
    """KEY=value lines. Blank lines and lines starting with # are ignored; one pair of surrounding quotes is removed."""
    out: dict[str, str] = {}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not key.replace("_", "").isalnum():
            raise ValueError(f"line {n}: expected KEY=value")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif value.startswith("#"):                 # KEY=   # comment  -> empty, as a shell reads it
            value = ""
        else:                                       # KEY=value  # comment  -> value
            for mark in (" #", "\t#"):
                value = value.split(mark, 1)[0]
            value = value.rstrip()
        out[key] = value
    return out


def load_env_file(path: Path) -> list[str]:
    """Puts the file's values into the environment unless already set. Returns the names it set."""
    set_now = []
    for key, value in parse_env_file(path.read_text()).items():
        if key not in os.environ:
            os.environ[key] = value
            set_now.append(key)
    return set_now


class SettingsMissing(RuntimeError):
    """A setting the system cannot run without is not set."""


def check_agents_configured() -> None:
    """Agents are the only way a case is processed (spec 006): refuse to start without a model and its endpoint."""
    provider = (os.environ.get("LOSS_MIT_MODEL_PROVIDER") or "ollama").strip().lower()
    if provider not in ("ollama", "anthropic"):
        raise SettingsMissing(f"LOSS_MIT_MODEL_PROVIDER must be ollama or anthropic (got {provider!r}).")
    second = "LOSS_MIT_ANTHROPIC_API_KEY" if provider == "anthropic" else "LOSS_MIT_OLLAMA_URL"
    for var in ("LOSS_MIT_MODEL", second):
        if not os.environ.get(var):
            raise SettingsMissing(f"{var} is not set. Agents are required; copy .env.example to .env and set it.")


def _tool_server_address() -> tuple[str, int]:
    from urllib.parse import urlparse
    u = urlparse(os.environ.get("LOSS_MIT_MCP_URL") or "http://127.0.0.1:8765/mcp")
    return u.hostname or "127.0.0.1", u.port or 8765


def start_tool_server(timeout_s: float):
    """Start the MCP tool server as a child process and wait until it accepts connections."""
    import socket
    import subprocess
    import sys
    import time
    host, port = _tool_server_address()
    child = subprocess.Popen([sys.executable, "-m", "loss_mit.mcp_server"], env=os.environ.copy(), cwd=ROOT)
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise SystemExit(f"The tool server stopped at start-up (exit code {child.returncode}).")
        try:
            socket.create_connection((host, port), timeout=0.3).close()
            return child
        except OSError:
            time.sleep(0.2)
    child.terminate()
    raise SystemExit(f"The tool server did not answer on {host}:{port} within {timeout_s:.0f} seconds.")


def main() -> None:
    env_file = Path(os.environ.get("LOSS_MIT_ENV_FILE", ROOT / ".env"))
    if env_file.exists():
        load_env_file(env_file)
    else:
        print(f"No {env_file.name} file found; using the environment and defaults. Copy .env.example to .env to set it up.")
    os.chdir(ROOT)                                   # config/, rules/ and data/ are found relative to the project folder
    if os.environ.get("LOSS_MIT_AGENTS"):
        print("LOSS_MIT_AGENTS is ignored: agents are always on.")
    try:
        check_agents_configured()
    except SettingsMissing as e:
        raise SystemExit(str(e))
    workflow = Path(os.environ.setdefault("LOSS_MIT_WORKFLOW_DIR", "var/workflow"))
    workflow.mkdir(parents=True, exist_ok=True)
    from loss_mit.graph import settings as S
    from loss_mit.workflow.store import WorkflowStore
    WorkflowStore(S.workflow_db_path()).close()      # create the state file first: the tool server opens it read-only
    child = start_tool_server(float(os.environ.get("LOSS_MIT_MCP_TIMEOUT_S", "10")) + 10)
    try:
        import uvicorn
        uvicorn.run("loss_mit.api.app:create_app", factory=True, host=os.environ.get("LOSS_MIT_HOST", "127.0.0.1"),
                    port=int(os.environ.get("LOSS_MIT_PORT", "8000")), log_level=os.environ.get("LOSS_MIT_LOG_LEVEL", "info"))
    finally:
        child.terminate()


if __name__ == "__main__":
    main()
