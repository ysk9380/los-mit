"""The agents' connection to the MCP tool server (spec 006).

The agent loop is synchronous and the MCP SDK is async, so one background thread runs an event loop that holds one long-lived
session; `call` and `list_tools` hand work to it and wait. Any connection or timeout problem raises ToolsUnavailable, which
stops the agent run with the reason TOOLS_UNAVAILABLE.

A replay never reaches this module: its tool calls are served from the audit log, and `ReplayTools` stands in so nothing
connects to a server."""
from __future__ import annotations

import asyncio
import json
import threading
from typing import Any, Optional

BOUND = ("case_id", "run_no")        # supplied by the client, never by a model


class ToolsUnavailable(RuntimeError):
    """The tool server cannot be reached, timed out, or returned nothing usable."""


class McpToolClient:
    def __init__(self, url: str | None = None, timeout_s: float = 10.0, server: Any = None):
        """`url`: streamable HTTP address of the server. `server`: a FastMCP app to talk to in memory (tests)."""
        if not url and server is None:
            raise ValueError("an MCP url or an in-memory server is required")
        self.url, self.server, self.timeout_s = url, server, float(timeout_s)
        self._lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._session = None
        self._stop: Optional[asyncio.Event] = None
        self._tools: Optional[dict[str, dict]] = None

    @classmethod
    def in_memory(cls, server: Any, timeout_s: float = 10.0) -> "McpToolClient":
        return cls(server=getattr(server, "_mcp_server", server), timeout_s=timeout_s)

    # ---- connection ---------------------------------------------------------------------------------------------
    def _start(self) -> None:
        with self._lock:
            if self._session is not None:
                return
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                self._thread = threading.Thread(target=self._loop.run_forever, name="mcp-client", daemon=True)
                self._thread.start()
            ready: "asyncio.Future" = asyncio.run_coroutine_threadsafe(self._isolated(self._connect()), self._loop)
            try:
                ready.result(timeout=self.timeout_s)
            except Exception as e:
                ready.cancel()
                raise ToolsUnavailable(f"cannot connect to the tool server: {type(e).__name__}") from e

    async def _connect(self) -> None:
        from contextlib import AsyncExitStack
        from mcp.client.session import ClientSession
        stack = AsyncExitStack()
        try:
            if self.server is not None:
                from mcp.shared.memory import create_connected_server_and_client_session
                session = await stack.enter_async_context(create_connected_server_and_client_session(self.server))
            else:
                from mcp.client.streamable_http import streamablehttp_client
                r, w, _ = await stack.enter_async_context(streamablehttp_client(self.url, timeout=self.timeout_s))
                session = await stack.enter_async_context(ClientSession(r, w))
                await session.initialize()
        except BaseException:
            await stack.aclose()
            raise
        self._session, self._stack = session, stack

    def _reset(self) -> None:
        """Forget a broken session so the next call reconnects."""
        with self._lock:
            session, self._session, self._tools = self._session, None, None
        if session is not None and self._loop is not None:
            asyncio.run_coroutine_threadsafe(self._stack.aclose(), self._loop)

    def close(self) -> None:
        self._reset()
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._loop = None

    @staticmethod
    async def _isolated(coro):
        """asyncio copies the caller's context into a task started from another thread. The tool server must not inherit the
        audit scope of the node that is calling it (in memory, as in tests, the server shares this process): only the client's
        own call is logged, never the server's inner functions."""
        from loss_mit.audit.wrap import CTX, _PARENT
        CTX.set(None)
        _PARENT.set(None)
        return await coro

    def _run(self, coro):
        self._start()
        try:
            return asyncio.run_coroutine_threadsafe(self._isolated(coro), self._loop).result(timeout=self.timeout_s)
        except Exception as e:
            self._reset()
            raise ToolsUnavailable(f"the tool server did not answer: {type(e).__name__}") from e

    # ---- tools --------------------------------------------------------------------------------------------------
    def _listing(self) -> dict[str, dict]:
        if self._tools is None:
            async def go():
                return (await self._session.list_tools()).tools
            self._tools = {t.name: {"description": t.description or "", "schema": t.inputSchema or {"type": "object", "properties": {}}}
                           for t in self._run(go())}
        return self._tools

    def params(self, name: str) -> Optional[set[str]]:
        """The argument names a model may supply for a tool (the bound ones removed); None if unknown."""
        t = self._listing().get(name)
        return None if t is None else set((t["schema"].get("properties") or {})) - set(BOUND)

    def specs(self, allowed: list[str]) -> list[dict]:
        """Function specs for the allow-listed tools, with the bound parameters hidden from the model."""
        listing = self._listing()
        missing = [n for n in allowed if n not in listing]
        if missing:
            raise ValueError(f"the tool server has no tool named: {', '.join(missing)}")
        out = []
        for n in allowed:
            sch = json.loads(json.dumps(listing[n]["schema"]))
            sch["properties"] = {k: v for k, v in (sch.get("properties") or {}).items() if k not in BOUND}
            sch["required"] = [k for k in sch.get("required", []) if k not in BOUND]
            sch.pop("title", None)
            out.append({"type": "function", "function": {"name": n, "description": listing[n]["description"], "parameters": sch}})
        return out

    def call(self, name: str, args: dict) -> dict:
        """Call one tool. `args` already holds the bound case_id and run_no. Returns the result object."""
        async def go():
            return await self._session.call_tool(name, args)
        res = self._run(go())
        text = res.content[0].text if res.content else ""
        if res.isError:
            return {"error": (text or "tool error")[:200]}
        try:
            out = json.loads(text) if text else {}
        except ValueError as e:
            raise ToolsUnavailable("the tool server returned something that is not JSON") from e
        return out if isinstance(out, dict) else {"items": out}


class ReplayTools:
    """Stands in for the client in a replay: every call is served from the audit log before it would get here."""

    def params(self, name: str):
        return None

    def specs(self, allowed: list[str]) -> list[dict]:
        return [{"type": "function", "function": {"name": n, "description": "", "parameters": {"type": "object", "properties": {}}}}
                for n in allowed]

    def call(self, name: str, args: dict) -> dict:
        raise RuntimeError(f"replay: the call to {name} was not found in the log")

    def close(self) -> None:
        pass
