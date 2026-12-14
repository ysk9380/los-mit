"""Spec 007 T001: prove the pinned Langfuse client works on this Python, with no server.

Builds a client with an in-memory span exporter, opens one span with a nested generation and a nested tool
observation, shuts down, and prints what was exported. With --live it also runs auth_check() against the
workbench named in .env (LOSS_MIT_LANGFUSE_URL and keys).

Usage: .venv/bin/python scripts/langfuse_smoke.py [--live]
"""
from __future__ import annotations

import importlib.metadata as md
import os
import platform
import sys


def offline() -> bool:
    from langfuse import Langfuse
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exp = InMemorySpanExporter()
    lf = Langfuse(public_key="pk-lf-smoke", secret_key="sk-lf-smoke", base_url="http://127.0.0.1:9", span_exporter=exp)
    with lf.start_as_current_observation(name="case", as_type="span"):
        with lf.start_as_current_observation(name="model", as_type="generation", model="smoke") as g:
            g.update(output={"ok": True})
        with lf.start_as_current_observation(name="tool", as_type="tool") as t:
            t.update(output={"ok": True})
    lf.shutdown()
    spans = exp.get_finished_spans()
    by_id = {s.context.span_id: s.name for s in spans}
    for s in spans:
        print(f"  span {s.name!r} parent={by_id.get(s.parent.span_id) if s.parent else None!r}")
    names = {s.name for s in spans}
    ok = names == {"case", "model", "tool"} and all(
        (by_id.get(s.parent.span_id) if s.parent else None) == ("case" if s.name != "case" else None) for s in spans)
    return ok


def live() -> bool:
    from langfuse import Langfuse
    url, pk, sk = (os.environ.get(k, "") for k in ("LOSS_MIT_LANGFUSE_URL", "LOSS_MIT_LANGFUSE_PUBLIC_KEY", "LOSS_MIT_LANGFUSE_SECRET_KEY"))
    if not (url and pk and sk):
        print("  live: LOSS_MIT_LANGFUSE_URL and both keys must be set")
        return False
    lf = Langfuse(public_key=pk, secret_key=sk, base_url=url, timeout=5)
    try:
        ok = bool(lf.auth_check())
    except Exception as e:  # report, don't hide
        print(f"  live: auth_check failed: {type(e).__name__}: {e}")
        ok = False
    lf.shutdown()
    return ok


def main() -> int:
    print(f"python {platform.python_version()}, langfuse {md.version('langfuse')}, opentelemetry-sdk {md.version('opentelemetry-sdk')}")
    ok = offline()
    print(f"offline (in-memory exporter): {'PASS' if ok else 'FAIL'}")
    if "--live" in sys.argv:
        from pathlib import Path

        from loss_mit.serve import load_env_file
        env = Path(__file__).resolve().parents[1] / ".env"
        if env.exists():
            load_env_file(env)
        lv = live()
        print(f"live auth_check: {'PASS' if lv else 'FAIL'}")
        ok = ok and lv
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
