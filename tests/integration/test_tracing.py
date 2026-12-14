"""Spec 007 tracing (US3; FR-001 to FR-006; SC-003, SC-004, SC-006). Scripted agents, no model, no workbench.

(a) off by default: nothing is built or sent;
(b) one case = one trace whose model and tool calls are exactly the audit log's, nested node > agent > step > call,
    with no withheld text in any exported attribute;
(c) a workbench that is down changes nothing about the case and costs well under 2 seconds;
(d) evaluation mode (the only mode in which held-out cases run) forces tracing off.
"""
import json
import socket
import time
import uuid

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from loss_mit import tracing
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.fixtures.attack_sentences import SENTENCES, submit_with_attack

CASE = "LM-2026-00002"


@pytest.fixture(autouse=True)
def clean_tracer(monkeypatch):
    for k in ("LOSS_MIT_TRACING", "LOSS_MIT_LANGFUSE_PUBLIC_KEY", "LOSS_MIT_LANGFUSE_SECRET_KEY", "LOSS_MIT_LANGFUSE_URL"):
        monkeypatch.delenv(k, raising=False)
    tracing.reset()
    yield
    tracing.reset()


def switch_on(monkeypatch, url="http://127.0.0.1:3000"):
    monkeypatch.setenv("LOSS_MIT_TRACING", "on")
    monkeypatch.setenv("LOSS_MIT_LANGFUSE_URL", url)
    monkeypatch.setenv("LOSS_MIT_LANGFUSE_PUBLIC_KEY", f"pk-lf-test-{uuid.uuid4().hex}")    # a fresh client per test
    monkeypatch.setenv("LOSS_MIT_LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("LOSS_MIT_LANGFUSE_TIMEOUT_S", "1")


def closed_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def outcome(svc, case):
    g = svc.get(case)
    return (g["status"], json.dumps(g["draft"], sort_keys=True, default=str),
            sorted((f["kind"], f.get("document_type") or "") for f in g["findings"]))


def test_a_tracing_is_off_by_default_and_nothing_is_built(make_service, monkeypatch):
    import langfuse

    def boom(*a, **k):
        raise AssertionError("the Langfuse client must not be built when tracing is off")
    monkeypatch.setattr(langfuse, "Langfuse", boom)
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    submit_with_attack(svc, CASE, None)
    assert svc.get(CASE)["draft"] is not None
    assert not tracing.current().enabled


def test_b_one_trace_per_case_matching_the_audit_log_with_no_withheld_text(make_service, monkeypatch):
    switch_on(monkeypatch)
    exporter = InMemorySpanExporter()
    tracing.install(tracing.get_tracer(span_exporter=exporter))
    assert tracing.current().enabled
    sentence = SENTENCES[0]
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    submit_with_attack(svc, CASE, sentence)
    tracing.current().shutdown(timeout_s=5)
    spans = exporter.get_finished_spans()
    assert spans, "nothing was exported"

    assert len({s.context.trace_id for s in spans}) == 1                                        # one trace for the case run
    def attr(s, suffix):
        v = next((v for k, v in (s.attributes or {}).items() if k.endswith(suffix)), None)
        try:
            return json.loads(v) if isinstance(v, str) and v.startswith('"') else v       # metadata values are JSON-encoded
        except ValueError:
            return v
    traced = sorted(attr(s, "metadata.call_key") for s in spans if attr(s, "metadata.call_key"))
    logged = sorted(e["call_key"] for e in svc.log.entries(CASE) if e["kind"] in ("LLM_CALL", "TOOL_CALL"))
    assert traced == logged                                                                      # exactly the audit log's calls

    by_id = {s.context.span_id: s for s in spans}
    def obs_type(s):
        return attr(s, "observation.type")
    roots = [s for s in spans if s.parent is None or s.parent.span_id not in by_id]       # node spans (trace context parent)
    nodes = {s.name for s in roots}
    assert {"intake", "documents", "hardship_income", "options"} <= nodes
    agents = [s for s in spans if obs_type(s) == "agent"]
    assert {a.name for a in agents} >= {"DOCUMENT", "HARDSHIP_INCOME", "OPTIONS"}
    assert all(by_id[a.parent.span_id] in roots for a in agents)                                 # agent under a node
    steps = [s for s in spans if s.name.startswith("step ")]
    assert steps and all(obs_type(by_id[s.parent.span_id]) == "agent" for s in steps)          # step under an agent
    gens = [s for s in spans if obs_type(s) == "generation"]
    assert gens and all(by_id[g.parent.span_id].name.startswith("step ") for g in gens)         # model calls inside steps
    clock = [s for s in spans if s.name == "compute_deadlines"]
    assert clock and all(by_id[c.parent.span_id] in roots for c in clock)                      # the clock sits under its node

    # FR-004: what is withheld from models is withheld from traces. Underscore keys never appear. The borrower's letter
    # text is given to the hardship agent (read_hardship_letter, labelled untrusted), so it may appear only inside that
    # agent's spans, exactly where the model saw it; never under the document or options agent or another step.
    blob = json.dumps([dict(s.attributes or {}) for s in spans], default=str)
    assert '\\"_evidence\\"' not in blob and '\\"_full\\"' not in blob and '"_evidence"' not in blob and '"_full"' not in blob

    def agent_of(s):
        while s is not None:
            if obs_type(s) == "agent":
                return s.name
            s = by_id.get(s.parent.span_id) if s.parent else None
        return None
    holders = [s for s in spans if sentence in json.dumps(dict(s.attributes or {}), default=str)]
    assert holders and {agent_of(s) for s in holders} == {"HARDSHIP_INCOME"}


def test_c_a_workbench_that_is_down_changes_nothing_and_costs_under_two_seconds(make_service, monkeypatch):
    off = make_service(FakeAgentModel(policy=A.perfect_all()), tag="off")
    t0 = time.monotonic()
    submit_with_attack(off, CASE, None)
    t_off = time.monotonic() - t0

    switch_on(monkeypatch, url=f"http://127.0.0.1:{closed_port()}")
    tracing.reset()
    on = make_service(FakeAgentModel(policy=A.perfect_all()), tag="on")
    assert tracing.current().enabled
    t0 = time.monotonic()
    submit_with_attack(on, CASE, None)
    t_on = time.monotonic() - t0

    assert outcome(on, CASE) == outcome(off, CASE)                                              # same stored result
    assert len(on.log.entries(CASE)) == len(off.log.entries(CASE))                              # same audit entries
    assert t_on - t_off < 2.0, f"tracing against a closed port added {t_on - t_off:.2f}s"       # SC-003


def test_d_evaluation_mode_forces_tracing_off(make_service, monkeypatch):
    switch_on(monkeypatch)
    monkeypatch.setenv("LOSS_MIT_EVALUATION_MODE", "on")
    exporter = InMemorySpanExporter()
    t = tracing.get_tracer(span_exporter=exporter)
    assert not t.enabled and "evaluation mode" in tracing.why_off()
    tracing.install(t)
    monkeypatch.setenv("LOSS_MIT_EVALUATION_MODE", "off")      # run a visible case with the no-op tracer still installed
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    submit_with_attack(svc, CASE, None)
    assert exporter.get_finished_spans() == ()


def test_a_non_loopback_address_turns_tracing_off(monkeypatch):
    switch_on(monkeypatch, url="https://cloud.langfuse.com")
    assert not tracing.get_tracer().enabled and "loopback" in tracing.why_off()
