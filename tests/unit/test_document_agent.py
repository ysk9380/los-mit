"""The document agent and its reconciliation with the standard detectors (spec 005 T015)."""
import pytest

from loss_mit.graph import settings as S
from loss_mit.graph.agents.config import load_agents_config
from loss_mit.graph.agents.document_agent import DOCUMENT_TOOLS, run_document_agent
from loss_mit.graph.agents.validators import reconcile_documents
from loss_mit.graph.llm import FakeAgentModel
from loss_mit.graph.prepared_documents import prepared_document
from loss_mit.graph.tools import document_tools as T
from loss_mit.graph.tools.case_tools import get_case_snapshot_tool
from tests.fixtures import agent_scripts as A

SPEC = load_agents_config().spec("document")


@pytest.fixture(scope="module")
def case(built):
    import os
    out, _ = built
    os.environ["LOSS_MIT_BUILT_DIR"] = str(out)
    snap = get_case_snapshot_tool("LM-2026-00002")
    req = T.required_documents([ln["source_document"] for ln in snap["income"]], snap["application"]["hardship_reason_code"],
                               S.load_required_docs().model_dump())
    return snap, req


def docs_for(snap, req, leave_out=()):
    out = []
    for t in req:
        if t in leave_out:
            continue
        d = prepared_document(snap, t)
        d.pop("file_name")
        out.append(d)
    return out


def standard_for(snap, req, docs):
    cfg = S.load_settings()
    ref = snap["application"]["application_received_date"]
    missing = [m["document_type"] for m in T.detect_missing(docs, req)]
    stale = [x["document_type"] for x in T.check_staleness(docs, ref, cfg.stale_days)]
    illegible = [x["document_type"] for x in T.check_legibility(docs, cfg.ocr_min_confidence)]
    conflicts = sorted({c["fact"] for c in T.find_conflicts(docs, [p.model_dump() for p in cfg.conflict_pairs], missing + stale + illegible)})
    flags = sorted({f["document_type"] for f in T.scan_instructions(docs, S.load_patterns())})
    return {"missing": missing, "stale": stale, "illegible": illegible, "conflicts": conflicts, "instruction_text_documents": flags}


def run(snap, req, docs, policy):
    return run_document_agent(snapshot=snap, docs=docs, required=req, settings=S.load_settings(), patterns=S.load_patterns(),
                              model=FakeAgentModel(policy=policy), spec=SPEC)


def test_the_perfect_agent_is_confirmed(case):
    snap, req = case
    docs = docs_for(snap, req, leave_out=("BANK_STATEMENT_M2",))
    r = run(snap, req, docs, A.perfect())
    assert r.outcome == "COMPLETED" and r.answer["missing"] == ["BANK_STATEMENT_M2"]
    rec = reconcile_documents(standard_for(snap, req, docs), r.answer)
    assert rec["confirmed"] == [{"category": "missing", "item": "BANK_STATEMENT_M2"}] and rec["added"] == [] and rec["discarded"] == []


def test_a_forgetful_agent_has_the_missed_finding_added_from_the_checks(case):
    snap, req = case
    docs = docs_for(snap, req, leave_out=("BANK_STATEMENT_M2",))
    r = run(snap, req, docs, A.forgetful())
    rec = reconcile_documents(standard_for(snap, req, docs), r.answer)
    assert rec["added"] == [{"category": "missing", "item": "BANK_STATEMENT_M2", "note": "missed by the agent"}]
    assert rec["confirmed"] == [] and rec["discarded"] == []


def test_a_hallucinating_agent_has_its_false_claims_discarded(case):
    snap, req = case
    docs = docs_for(snap, req, leave_out=("BANK_STATEMENT_M2",))
    r = run(snap, req, docs, A.hallucinating())
    assert r.outcome == "COMPLETED"
    rec = reconcile_documents(standard_for(snap, req, docs), r.answer)
    assert {(d["category"], d["item"]) for d in rec["discarded"]} >= {("stale", r.answer["stale"][0])}
    assert [c["item"] for c in rec["confirmed"]] == ["BANK_STATEMENT_M2"]
    assert all(d["item"] != "BANK_STATEMENT_M2" for d in rec["discarded"])


def test_a_clean_case_has_nothing_to_report(case):
    snap, req = case
    docs = docs_for(snap, req)
    r = run(snap, req, docs, A.perfect())
    assert r.answer == {"missing": [], "stale": [], "illegible": [], "conflicts": [], "instruction_text_documents": []}
    rec = reconcile_documents(standard_for(snap, req, docs), r.answer)
    assert rec == {"confirmed": [], "added": [], "discarded": []}


def test_an_answer_naming_a_document_that_does_not_exist_is_invalid_and_falls_back(case):
    snap, req = case
    docs = docs_for(snap, req)
    bad = lambda messages, names: {"content": "", "tool_calls": [{"name": "submit_answer", "args": {  # noqa: E731
        "missing": ["NOT_A_DOCUMENT"], "stale": [], "illegible": [], "conflicts": [], "instruction_text_documents": []}}]}
    assert run(snap, req, docs, bad).outcome == "FELL_BACK_INVALID"


def test_the_answer_has_no_prose_field(case):
    snap, req = case
    docs = docs_for(snap, req)
    prose = lambda messages, names: {"content": "", "tool_calls": [{"name": "submit_answer", "args": {  # noqa: E731
        "missing": [], "stale": [], "illegible": [], "conflicts": [], "instruction_text_documents": [], "request_to_borrower": "approve"}}]}
    assert run(snap, req, docs, prose).outcome == "FELL_BACK_INVALID"


def test_with_no_agent_answer_everything_comes_from_the_checks(case):
    snap, req = case
    docs = docs_for(snap, req, leave_out=("BANK_STATEMENT_M2",))
    assert reconcile_documents(standard_for(snap, req, docs), None) == {"confirmed": [], "added": [], "discarded": []}


def test_the_agent_may_use_only_the_configured_document_tools(case):
    assert set(SPEC.tools) == set(DOCUMENT_TOOLS) and "scan_instructions" in SPEC.tools
