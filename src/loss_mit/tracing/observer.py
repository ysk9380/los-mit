"""Turns audit-layer events into one Langfuse trace per case run (spec 007, research R4, contracts/trace-shape.md).

`audit/wrap.py` calls these methods at node start and end, at the start and end of every audited call, and for the
AGENT_STEP / AGENT_STOP events. So a trace can only show calls the audit log also holds, nested as:

    case trace (id from "<case_id>#<run_no>")
      node span            one per workflow step
        agent              DOCUMENT, HARDSHIP_INCOME, OPTIONS (inside their nodes)
          step <n>         one per agent iteration
            generation     a model call (LLM_CALL)
            tool           a tool call (TOOL_CALL)

Rules: no method raises (an error is logged once as a warning and dropped); nothing here calls flush(), so a case never
waits on the workbench; inputs and outputs are masked by the client (`mask.py`) before export; replay is never traced
(the audit wrapper does not call the tracer in replay mode).
"""
from __future__ import annotations

import contextvars
import functools
import logging
import threading
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("loss_mit.tracing")

_warned: set[str] = set()
_warn_lock = threading.Lock()


def _warn_once(what: str, e: BaseException) -> None:
    with _warn_lock:
        if what in _warned:
            return
        _warned.add(what)
    log.warning("tracing: %s failed and was skipped (%s); the case is not affected", what, type(e).__name__)


def _safe(fn):
    @functools.wraps(fn)
    def wrapper(self, *a, **kw):
        try:
            return fn(self, *a, **kw)
        except Exception as e:
            _warn_once(fn.__name__, e)
            return None
    return wrapper


class Tracer:
    """The interface the audit wrapper calls. The base class does nothing."""
    enabled = False

    def bind_parent(self, case_id: str, trace_id: str, parent_span_id: str | None = None) -> None: ...
    def unbind_parent(self, case_id: str) -> None: ...
    def node_start(self, case_id: str, run_no: int, node: str) -> None: ...
    def node_end(self, error: BaseException | None = None) -> None: ...
    def step_done(self) -> None: ...
    def call_start(self, kind: str, name: str, call_key: str, input: Any) -> None: ...
    def call_end(self, output: Any = None, error: BaseException | None = None) -> None: ...
    def event(self, kind: str, name: str, input: Any = None, output: Any = None) -> None: ...
    def shutdown(self, timeout_s: float = 2.0) -> None: ...


class NoopTracer(Tracer):
    pass


@dataclass
class _NodeState:
    node: Any
    case_id: str
    run_no: int
    agent: Any = None
    agent_name: str | None = None
    step: Any = None
    calls: list = field(default_factory=list)       # open call observations, innermost last


_STATE: contextvars.ContextVar[_NodeState | None] = contextvars.ContextVar("loss_mit_trace_node", default=None)


def _model_of(name: str, input: Any) -> str | None:
    try:
        kw = (input or {}).get("kwargs") or {}
        m = kw.get("model") or kw.get("model_name")
        return str(m) if m else None
    except Exception:
        return None


class LangfuseTracer(Tracer):
    enabled = True

    def __init__(self, client):
        self.client = client
        self._parents: dict[str, dict] = {}         # case_id -> trace context set by an evaluation run
        self._lock = threading.Lock()

    # ---- evaluation runs nest the case under their own item trace ------------------------------------------------
    @_safe
    def bind_parent(self, case_id: str, trace_id: str, parent_span_id: str | None = None) -> None:
        ctx = {"trace_id": trace_id}
        if parent_span_id:
            ctx["parent_span_id"] = parent_span_id
        with self._lock:
            self._parents[case_id] = ctx

    @_safe
    def unbind_parent(self, case_id: str) -> None:
        with self._lock:
            self._parents.pop(case_id, None)

    def _trace_context(self, case_id: str, run_no: int) -> dict:
        with self._lock:
            bound = self._parents.get(case_id)
        if bound:
            return dict(bound)
        return {"trace_id": self.client.create_trace_id(seed=f"{case_id}#{run_no}")}

    # ---- nodes -------------------------------------------------------------------------------------------------
    @_safe
    def node_start(self, case_id: str, run_no: int, node: str) -> None:
        span = self.client.start_observation(trace_context=self._trace_context(case_id, run_no), name=node, as_type="span",
                                             metadata={"case_id": case_id, "run_no": run_no})
        try:
            from langfuse import LangfuseOtelSpanAttributes as A
            otel = span._otel_span
            otel.set_attribute(A.TRACE_NAME, "case")
            otel.set_attribute(A.TRACE_SESSION_ID, case_id)
        except Exception:
            pass
        _STATE.set(_NodeState(node=span, case_id=case_id, run_no=run_no))

    @_safe
    def node_end(self, error: BaseException | None = None) -> None:
        st = _STATE.get()
        if st is None:
            return
        try:
            for c in reversed(st.calls):
                c.end()
            self._close_agent(st)
            if error is not None and "Interrupt" in type(error).__name__:
                st.node.update(metadata={"paused": True})          # a pause for a person, not a failure
            elif error is not None:
                st.node.update(level="ERROR", status_message=f"{type(error).__name__}")
            st.node.end()
        finally:
            _STATE.set(None)

    @_safe
    def step_done(self) -> None:
        """The node's own work is over (the clock runs next): close any open agent so later calls sit under the node."""
        st = _STATE.get()
        if st is not None:
            self._close_agent(st)

    # ---- agents ------------------------------------------------------------------------------------------------
    def _close_agent(self, st: _NodeState, reason: str | None = None) -> None:
        if st.step is not None:
            st.step.end()
            st.step = None
        if st.agent is not None:
            if reason:
                st.agent.update(metadata={"stop_reason": reason})
            st.agent.end()
            st.agent, st.agent_name = None, None

    @_safe
    def event(self, kind: str, name: str, input: Any = None, output: Any = None) -> None:
        st = _STATE.get()
        if st is None:
            return
        name = str(name).upper()                     # as the stored agent runs name them (DOCUMENT, OPTIONS, ...)
        if kind == "AGENT_STEP":
            if st.agent is None or st.agent_name != name:
                self._close_agent(st)
                st.agent = st.node.start_observation(name=name, as_type="agent")
                st.agent_name = name
            if st.step is not None:
                st.step.end()
            n = (input or {}).get("iteration") if isinstance(input, dict) else None
            st.step = st.agent.start_observation(name=f"step {n}" if n else "step", as_type="span")
        elif kind == "AGENT_STOP":
            reason = (output or {}).get("reason") if isinstance(output, dict) else None
            if st.agent is not None:
                st.agent.create_event(name="stop", output={"reason": reason})
            self._close_agent(st, reason=reason)

    # ---- audited calls -----------------------------------------------------------------------------------------
    @_safe
    def call_start(self, kind: str, name: str, call_key: str, input: Any) -> None:
        st = _STATE.get()
        if st is None:
            st_parent = None
        else:
            st_parent = st.calls[-1] if st.calls else (st.step or st.agent or st.node)
        if st_parent is None:
            return
        meta = {"call_key": call_key}
        if kind == "LLM_CALL":
            obs = st_parent.start_observation(name=name, as_type="generation", input=input, metadata=meta,
                                              model=_model_of(name, input))
        else:
            obs = st_parent.start_observation(name=name, as_type="tool", input=input, metadata=meta)
        st.calls.append(obs)

    @_safe
    def call_end(self, output: Any = None, error: BaseException | None = None) -> None:
        st = _STATE.get()
        if st is None or not st.calls:
            return
        obs = st.calls.pop()
        if error is not None:
            obs.update(level="ERROR", status_message=f"{type(error).__name__}: {str(error)[:300]}")
        else:
            extra = {}
            if isinstance(output, dict):
                if isinstance(output.get("model"), str):
                    extra["model"] = output["model"]
                if isinstance(output.get("usage"), dict):     # token counts; Langfuse prices them by model name
                    extra["usage_details"] = {k: int(v) for k, v in output["usage"].items() if isinstance(v, (int, float))}
            obs.update(output=output, **extra)
        obs.end()

    # ---- shutdown: bounded, off the case path ------------------------------------------------------------------
    def shutdown(self, timeout_s: float = 2.0) -> None:
        def _go():
            try:
                self.client.shutdown()
            except Exception as e:
                _warn_once("shutdown", e)
        t = threading.Thread(target=_go, name="langfuse-shutdown", daemon=True)
        t.start()
        t.join(timeout=max(0.1, timeout_s))
        if t.is_alive():
            log.warning("tracing: the workbench did not take the last traces within %.1fs; they were dropped", timeout_s)
