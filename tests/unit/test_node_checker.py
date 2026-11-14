"""Independent checker (T066): sees the case record only, recomputes with the same engine, never edits the draft."""
import json

import pytest

from loss_mit.audit.log import AuditLog
from loss_mit.graph import settings as S
from loss_mit.graph.env import Env
from loss_mit.graph.llm import FakeModel
from loss_mit.graph.nodes.checker import checker
from loss_mit.graph.service import CaseWorkflowService
from loss_mit.graph.tools import checker_tools as C
from loss_mit.workflow.store import WorkflowStore


def state(cid, v=1):
    return {"case_id": cid, "run_no": 1, "draft_version": v}


def keys_deep(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from keys_deep(v)
    elif isinstance(o, list):
        for v in o:
            yield from keys_deep(v)


def test_the_checker_input_is_the_record_only_with_no_reasoning(wf, clean_case_id):
    wf.submit(clean_case_id)
    rec = C.build_record(wf.store, clean_case_id, 1, 1)
    assert set(rec) == set(C.RECORD_KEYS)
    non_snapshot = {k: v for k, v in rec.items() if k != "case"}
    assert not [k for k in keys_deep(non_snapshot) if any(w in k.lower() for w in C.BANNED_WORDS)]
    # the hardship step's explanation text and the income step's per-line workings are not in the record
    a = wf.store.assessment(clean_case_id, 1)
    blob = json.dumps(rec)
    assert a["support"] not in blob and "income_lines" not in blob and a["income_basis"] not in blob
    rep = wf.store.checker_report(clean_case_id, 1)
    assert rep["input_manifest"]["keys"] == sorted(C.RECORD_KEYS)


def test_a_consistent_draft_agrees_with_its_checks_listed(wf, clean_case_id):
    wf.submit(clean_case_id)
    rep = wf.get(clean_case_id)["checker"]
    assert rep["verdict"] == "AGREES"
    assert {c["name"] for c in rep["checks"]} >= {"eligibility_recompute", "terms_recompute", "citations_exist",
                                                  "letter_figures"}
    assert all(c["result"] == "PASS" for c in rep["checks"])


def _tamper_term(wf, cid, name, new):
    row = wf.store.draft(cid)
    terms = row["terms"]
    for t in terms:
        if t["name"] == name:
            t["value"] = new
    wf.store._x("update draft_recommendation set terms_json=? where case_id=? and version=1", (json.dumps(terms), cid))


def test_a_changed_figure_is_disputed_by_name_and_the_draft_is_not_edited(wf, clean_case_id):
    wf.submit(clean_case_id)
    first = wf.store.draft(clean_case_id)["terms"][0]["name"]
    _tamper_term(wf, clean_case_id, first, "1.00")
    before = wf.store.draft(clean_case_id)
    checker(state(clean_case_id), wf.env)
    after = wf.store.draft(clean_case_id)
    rep = wf.store.checker_report(clean_case_id, 1)
    assert rep["verdict"] == "DISPUTES"
    bad = [c for c in rep["checks"] if c["result"] == "FAIL"]
    assert any(first in c["detail"] for c in bad)
    assert (after["terms"], after["outcome"], after["recommended_option"], after["payload"]) == \
           (before["terms"], before["outcome"], before["recommended_option"], before["payload"])
    f = [x for x in wf.store.findings(clean_case_id, 1) if x["kind"] == "CHECKER_DISPUTE"]
    assert f and f[0]["requires_ack"]


def test_model_judgement_is_advisory_and_its_name_is_recorded(tmp_path, built_env, clean_case_id, monkeypatch):
    monkeypatch.setenv("LOSS_MIT_WORKFLOW_DIR", str(tmp_path / "w"))
    fake = FakeModel({"LetterJudgement": {"consistent": False, "issues": ["the letter omits the rate"]}},
                     model="fake-checker-3b")
    from tests.fixtures.agents_env import make_env
    env = make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()), checker_model=fake)
    svc = CaseWorkflowService(env, str(S.checkpoint_db_path()))
    svc.submit(clean_case_id)
    rep = svc.get(clean_case_id)["checker"]
    lc = next(c for c in rep["checks"] if c["name"] == "letter_consistency")
    assert lc["result"] == "FAIL" and lc["advisory"] is True and "omits the rate" in lc["detail"]
    assert rep["verdict"] == "AGREES"            # an advisory model opinion does not change the verdict
    assert rep["model"] == "fake-checker-3b" != env.model.model
    sent = fake.calls[0]["messages"][1][1]
    assert "QUOTED_DATA_BEGIN" in sent and "reasoning" not in sent.lower()
    svc.close()


def test_without_a_checker_model_the_deterministic_checks_still_run(wf, clean_case_id):
    wf.submit(clean_case_id)
    assert wf.get(clean_case_id)["checker"]["model"] == "deterministic only"
