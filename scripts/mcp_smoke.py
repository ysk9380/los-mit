"""Smoke check for the MCP SDK (spec 006 T001): one tool, called in memory and over streamable HTTP on loopback.
Prints what actually happened. Run: .venv/bin/python scripts/mcp_smoke.py"""
import asyncio
import importlib.metadata
import socket
import sys
import threading
import time

from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session


def build() -> FastMCP:
    app = FastMCP("smoke", host="127.0.0.1", port=0)

    @app.tool()
    def add(a: int, b: int) -> int:
        """Add two integers."""
        return a + b
    return app


async def in_memory() -> str:
    app = build()
    async with create_connected_server_and_client_session(app._mcp_server) as client:
        tools = [t.name for t in (await client.list_tools()).tools]
        res = await client.call_tool("add", {"a": 2, "b": 3})
        return f"tools={tools} result={res.content[0].text}"


async def over_http() -> str:
    import uvicorn
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamablehttp_client
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    app = FastMCP("smoke", host="127.0.0.1", port=port)

    @app.tool()
    def add(a: int, b: int) -> int:
        """Add two integers."""
        return a + b
    server = uvicorn.Server(uvicorn.Config(app.streamable_http_app(), host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(50):
        if server.started:
            break
        time.sleep(0.1)
    async with streamablehttp_client(f"http://127.0.0.1:{port}/mcp") as (r, w, _):
        async with ClientSession(r, w) as client:
            await client.initialize()
            res = await client.call_tool("add", {"a": 4, "b": 5})
            out = f"result={res.content[0].text}"
    server.should_exit = True
    return out


if __name__ == "__main__":
    print("python", sys.version.split()[0], "mcp", importlib.metadata.version("mcp"))
    print("in-memory:", asyncio.run(in_memory()))
    print("http:", asyncio.run(over_http()))
