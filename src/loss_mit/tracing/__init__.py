"""Optional tracing to the local evaluation workbench (spec 007; constitution v1.3.0 Technical Constraints).

Off unless LOSS_MIT_TRACING=on, both Langfuse keys are set, the address is a loopback address, and evaluation mode
(the only mode in which held-out cases run) is off. When any of these fails the tracer is a no-op, and the Langfuse
client is never imported. A tracing problem never reaches a case: every tracer method swallows its own errors.
The audit log stays the record of truth; a trace is a view.
"""
from __future__ import annotations

import logging
import os
from urllib.parse import urlparse

from .observer import NoopTracer, Tracer

log = logging.getLogger("loss_mit.tracing")

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_current: Tracer = NoopTracer()
_installed = False


def _timeout() -> float:
    try:
        return float(os.environ.get("LOSS_MIT_LANGFUSE_TIMEOUT_S", "2"))
    except ValueError:
        return 2.0


def why_off() -> str | None:
    """The reason tracing is off, or None if every setting allows it. Never names a key value."""
    from loss_mit import config
    if os.environ.get("LOSS_MIT_TRACING", "off").strip().lower() != "on":
        return "LOSS_MIT_TRACING is not on"
    if config.evaluation_mode():
        return "evaluation mode is on (held-out cases may run), so tracing is forced off"
    if not os.environ.get("LOSS_MIT_LANGFUSE_PUBLIC_KEY") or not os.environ.get("LOSS_MIT_LANGFUSE_SECRET_KEY"):
        return "LOSS_MIT_LANGFUSE_PUBLIC_KEY or LOSS_MIT_LANGFUSE_SECRET_KEY is empty"
    host = urlparse(os.environ.get("LOSS_MIT_LANGFUSE_URL", "http://127.0.0.1:3000")).hostname
    if host not in _LOOPBACK:
        return "LOSS_MIT_LANGFUSE_URL is not a loopback address"
    return None


def get_tracer(*, span_exporter=None) -> Tracer:
    """A Langfuse-backed tracer when every setting allows it, else the no-op tracer."""
    reason = why_off()
    if reason is not None:
        if os.environ.get("LOSS_MIT_TRACING", "off").strip().lower() == "on":
            log.warning("tracing is off: %s", reason)
        return NoopTracer()
    try:
        from langfuse import Langfuse

        # the exporter retries each batch and logs every retry; keep only its final error per batch
        logging.getLogger("opentelemetry.exporter.otlp.proto.http.trace_exporter").setLevel(logging.ERROR)

        from .mask import mask
        from .observer import LangfuseTracer
        client = Langfuse(public_key=os.environ["LOSS_MIT_LANGFUSE_PUBLIC_KEY"],
                          secret_key=os.environ["LOSS_MIT_LANGFUSE_SECRET_KEY"],
                          base_url=os.environ.get("LOSS_MIT_LANGFUSE_URL", "http://127.0.0.1:3000"),
                          timeout=max(1, int(round(_timeout()))), mask=lambda *, data, **_: mask(data),
                          span_exporter=span_exporter)
        return LangfuseTracer(client)
    except Exception as e:  # tracing must never stop the system
        log.warning("tracing is off: the Langfuse client could not be created (%s)", type(e).__name__)
        return NoopTracer()


_atexit_set = False


def install(tracer: Tracer) -> None:
    """Make `tracer` the process tracer. An enabled tracer is also flushed, bounded, when the process exits (the API
    app has no shutdown hook of its own)."""
    global _current, _installed, _atexit_set
    _current, _installed = tracer, True
    if tracer.enabled and not _atexit_set:
        import atexit
        atexit.register(shutdown)
        _atexit_set = True


def installed() -> bool:
    return _installed


def current() -> Tracer:
    return _current


def reset() -> None:
    """Back to the no-op tracer (tests)."""
    global _current, _installed
    try:
        _current.shutdown(timeout_s=_timeout())
    finally:
        _current, _installed = NoopTracer(), False


def shutdown() -> None:
    _current.shutdown(timeout_s=_timeout())
