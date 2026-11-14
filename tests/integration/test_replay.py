"""Spec 003 User Story 8: the audit log alone reproduces the draft and the final state."""
import json
import shutil
import sqlite3

import pytest

from loss_mit.audit.log import AuditLog, LogIntegrityError
from loss_mit.audit.replay import replay
from loss_mit.workflow.models import DecisionIn


def run_to_final(wf, case_id):
    wf.submit(case_id)
    wf.decide(case_id, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))
    assert wf.get(case_id)["status"] == "FINAL"


def test_replay_reproduces_draft_and_final_without_any_outside_call(wf, clean_case_id, tmp_path, monkeypatch):
    run_to_final(wf, clean_case_id)
    original = wf.get(clean_case_id)

    def boom(*a, **k):
        raise AssertionError("replay must not call the case store, the rules engine or a model")
    monkeypatch.setattr("loss_mit.data.case_repository.CaseRepository.__init__", boom)
    monkeypatch.setattr("loss_mit.rules.evaluate_eligibility", boom)
    monkeypatch.setattr("loss_mit.rules.compute_terms", boom)
    # a copy of the log only, replayed into an empty environment
    shutil.copy(wf.log.path, tmp_path / "log_only.db")
    res = replay(clean_case_id, AuditLog(tmp_path / "log_only.db"), tmp_path / "replay_env")
    assert res["matches"], res["differences"]
    rebuilt = res["rebuilt"]
    assert json.dumps(rebuilt["draft"], sort_keys=True) == json.dumps(original["draft"], sort_keys=True)
    assert rebuilt["status"] == "FINAL" and rebuilt["final_outcome"] == original["final_outcome"]


def _tamper(path, sql):
    c = sqlite3.connect(path)
    c.execute("drop trigger audit_no_update")
    c.execute("drop trigger audit_no_delete")
    c.execute(sql)
    c.commit()
    c.close()


@pytest.mark.parametrize("sql,label", [
    ("update audit_entry set output_json='{\"x\":1}' where seq=(select min(seq) from audit_entry where kind='TOOL_CALL')",
     "edited row"),
    ("delete from audit_entry where seq=(select min(seq) from audit_entry where kind='TOOL_CALL')", "deleted row"),
    ("delete from audit_entry where kind='INPUT'", "missing kind"),
])
def test_altered_log_is_detected_and_not_replayed(wf, clean_case_id, tmp_path, sql, label):
    run_to_final(wf, clean_case_id)
    cp = tmp_path / "bad.db"
    shutil.copy(wf.log.path, cp)
    _tamper(cp, sql)
    with pytest.raises(LogIntegrityError):
        replay(clean_case_id, AuditLog(cp), tmp_path / "env")


def test_replay_endpoint(wf, clean_case_id):
    from fastapi.testclient import TestClient
    from loss_mit.api.app import create_app
    run_to_final(wf, clean_case_id)
    c = TestClient(create_app(wf))
    r = c.get(f"/cases/{clean_case_id}/replay")
    assert r.status_code == 200 and r.json()["matches"] is True
    assert c.get(f"/cases/{clean_case_id}/log").json()["entries"]
    assert "log" in c.get(f"/cases/{clean_case_id}?include=log").json()
    _tamper(wf.log.path, "update audit_entry set name='x' where seq=3")
    bad = c.get(f"/cases/{clean_case_id}/replay")
    assert bad.status_code == 409 and bad.json()["error"]["code"] == "LOG_INTEGRITY"
    assert bad.json()["error"]["detail"]["seq"] == 3


def test_a_case_whose_letter_check_used_a_checker_model_replays_too(make_service, clean_case_id, tmp_path):
    """Found when running with real models: the advisory checker's model call shifts later call keys, so a replay without a checker
    model could not find the clock's calls in the log."""
    from loss_mit.graph.llm import FakeModel
    fake = FakeModel({"LetterJudgement": {"consistent": True, "issues": []}}, model="fake-checker")
    svc = make_service(None, checker_model=fake)
    run_to_final(svc, clean_case_id)
    assert svc.get(clean_case_id)["checker"]["model"] == "fake-checker"
    shutil.copy(svc.log.path, tmp_path / "log.db")
    res = replay(clean_case_id, AuditLog(tmp_path / "log.db"), tmp_path / "env")
    assert res["matches"], res["differences"]
