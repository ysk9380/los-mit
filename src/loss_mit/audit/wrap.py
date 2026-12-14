"""Audit wrapper for tool calls, LLM calls and node transitions (spec 003, constitution V).

Every wrapped call is logged with a deterministic `call_key` (case, run, graph step, node, call index), so:
  * a node that re-runs after an interrupt does not log twice, and
  * in replay mode the same call is served from the source log instead of being executed.
Results pass through a JSON round trip in both modes, so a live run and its replay see identical values.
"""
from __future__ import annotations

import contextvars
import functools
import json
from dataclasses import dataclass
from typing import Any, Callable

from .log import AuditLog, LogIntegrityError, dumps, to_jsonable


def _tracer():
    """The optional evaluation tracer (spec 007). A view only: it never changes what is logged, and never raises."""
    try:
        from loss_mit import tracing
        return tracing.current()
    except Exception:
        return None


@dataclass
class RunContext:
    log: AuditLog
    case_id: str
    run_no: int
    step: int
    node: str
    source: AuditLog | None = None  # set in replay mode: serve calls from here
    counter: int = 0

    def key(self, suffix: str) -> str:
        return f"{self.case_id}:{self.run_no}:{self.step}:{self.node}:{suffix}"


CTX: contextvars.ContextVar[RunContext | None] = contextvars.ContextVar("audit_ctx", default=None)
# an audited call made inside another audited call gets a key under its parent ("<parent>.<n>"), so that serving the
# parent from the log in a replay (which skips the inner calls) cannot shift the keys of the calls that follow
_PARENT: contextvars.ContextVar[dict | None] = contextvars.ContextVar("audit_parent", default=None)


class ToolError(RuntimeError):
    """A logged tool failure replayed from the log."""


def _roundtrip(v: Any) -> Any:
    return json.loads(dumps(v))


def _call(kind: str, name: str, fn: Callable, args: tuple, kwargs: dict) -> Any:
    ctx = CTX.get()
    if ctx is None:  # not inside a run: no logging (unit use)
        return _roundtrip(fn(*args, **kwargs))
    parent = _PARENT.get()
    if parent is None:
        ctx.counter += 1
        key = ctx.key(f"{kind[0]}{ctx.counter}")
    else:
        parent["n"] += 1
        key = f"{parent['key']}.{parent['n']}"
    inp = {"args": to_jsonable(list(args)), "kwargs": to_jsonable(kwargs)}
    if ctx.source is not None:
        row = ctx.source.by_call_key(key)
        if row is None:
            raise LogIntegrityError(None, f"replay: no logged {kind} for {key} ({name})")
        out = row["output"]
        ctx.log.append(ctx.case_id, kind, ctx.node, name, inp, out, call_key=key)
        if isinstance(out, dict) and "__error__" in out:
            raise ToolError(out["__error__"])
        return out
    tr = _tracer()
    try:
        tr and tr.call_start(kind, name, key, inp)
    except Exception:
        pass
    tok = _PARENT.set({"key": key, "n": 0})
    try:
        out = _roundtrip(fn(*args, **kwargs))
    except Exception as e:
        _PARENT.reset(tok)
        ctx.log.append(ctx.case_id, kind, ctx.node, name, inp, {"__error__": f"{type(e).__name__}: {e}"}, call_key=key)
        try:
            tr and tr.call_end(error=e)
        except Exception:
            pass
        raise
    _PARENT.reset(tok)
    ctx.log.append(ctx.case_id, kind, ctx.node, name, inp, out, call_key=key)
    try:
        tr and tr.call_end(output=out)
    except Exception:
        pass
    return out


def audited(name: str | None = None, kind: str = "TOOL_CALL"):
    """Decorator for plain-Python tools (kind TOOL_CALL) and model calls (kind LLM_CALL)."""
    def deco(fn: Callable):
        label = name or fn.__name__

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            return _call(kind, label, fn, args, kwargs)
        wrapper.__audited__ = label
        return wrapper
    return deco


def call_audited(kind: str, name: str, fn: Callable, /, **kwargs) -> Any:
    """Make one audited call of `fn(**kwargs)` under a name chosen at run time (used by the agent toolbox)."""
    return _call(kind, name, fn, (), kwargs)


def log_event(kind: str, name: str, input: Any = None, output: Any = None, rule_refs=None, citations=None,
              key_suffix: str | None = None) -> None:
    """Log a non-call event (flag, citation, refusal, state change) in the current node scope."""
    ctx = CTX.get()
    if ctx is None:
        return
    ctx.counter += 1
    key = ctx.key(f"{kind[0]}{ctx.counter}")
    ctx.log.append(ctx.case_id, kind, ctx.node, name, input, output, rule_refs, citations, call_key=key)
    if ctx.source is None and kind in ("AGENT_STEP", "AGENT_STOP"):
        try:
            tr = _tracer()
            tr and tr.event(kind, name, input, output)
        except Exception:
            pass


class node_scope:
    """Context manager around one node execution: sets the context and logs NODE_START and NODE_END."""

    def __init__(self, log: AuditLog, case_id: str, run_no: int, step: int, node: str, source: AuditLog | None = None):
        self.ctx = RunContext(log, case_id, run_no, step, node, source)

    def __enter__(self):
        self._tok = CTX.set(self.ctx)
        c = self.ctx
        c.log.append(c.case_id, "NODE_START", c.node, c.node, call_key=c.key("start"))
        if c.source is None:                       # replay is never traced
            try:
                tr = _tracer()
                tr and tr.node_start(c.case_id, c.run_no, c.node)
            except Exception:
                pass
        return self.ctx

    def __exit__(self, et, ev, tb):
        c = self.ctx
        try:
            if et is None:
                c.log.append(c.case_id, "NODE_END", c.node, c.node, call_key=c.key("end"))
        finally:
            if c.source is None:
                try:
                    tr = _tracer()
                    tr and tr.node_end(error=ev)
                except Exception:
                    pass
            CTX.reset(self._tok)
        return False
