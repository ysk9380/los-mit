"""A case that ran with agents replays from its audit log alone: the same agent steps, findings and draft, with no model and
no outside call (spec 005 T032)."""
import json
import shutil
import sqlite3

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.audit.log import AuditLog, LogIntegrityError
from loss_mit.audit.replay import replay
from loss_mit.graph.llm import FakeAgentModel
from loss_mit.workflow.models import DecisionIn
from tests.fixtures import agent_scripts as A
from tests.integration.test_document_agent_flow import CASE, loan_of, open_case


def strip(runs):
    return [{"agent": r["agent"], "model": r["model"], "outcome": r["outcome"], "reconciliation": r["reconciliation"],
             "steps": [{k: v for k, v in s.items()} for s in r["steps"]]} for r in runs]


def keys(g):
    return sorted((f["kind"], f["document_type"], f["detail"], f["source"]) for f in g["findings"])


def run_case(make_service):
    svc = make_service(FakeAgentModel(policy=A.hallucinating(), model="scripted-7b"), tag="live")
    client = TestClient(create_app(svc))
    open_case(client)                                                    # one document left out: the agent runs and pauses
    client.post(f"/borrower/cases/{CASE}/documents", json={"loan_number": loan_of(CASE), "document_type": "BANK_STATEMENT_M2"})
    svc.decide(CASE, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))
    return svc, svc.get(CASE)


def test_replay_reproduces_agent_steps_findings_and_draft_with_no_outside_call(make_service, tmp_path, monkeypatch):
    svc, original = run_case(make_service)
    assert original["status"] == "FINAL" and len(original["agent_runs"]) >= 2          # the agent ran on both passes
    def boom(*a, **k):
        raise AssertionError("replay must not call the case store, the rules engine or a model")
    monkeypatch.setattr("loss_mit.data.case_repository.CaseRepository.__init__", boom)
    monkeypatch.setattr("loss_mit.rules.evaluate_eligibility", boom)
    monkeypatch.setattr("loss_mit.rules.compute_terms", boom)
    shutil.copy(svc.log.path, tmp_path / "log_only.db")
    res = replay(CASE, AuditLog(tmp_path / "log_only.db"), tmp_path / "replay_env")
    assert res["matches"], res["differences"]
    rebuilt = res["rebuilt"]
    assert strip(rebuilt["agent_runs"]) == strip(original["agent_runs"])
    assert keys(rebuilt) == keys(original)
    assert json.dumps(rebuilt["draft"], sort_keys=True) == json.dumps(original["draft"], sort_keys=True)
    assert rebuilt["status"] == "FINAL" and rebuilt["agent_runs"][0]["model"] == "scripted-7b"


def test_an_altered_agent_step_is_detected_and_not_replayed(make_service, tmp_path):
    svc, _ = run_case(make_service)
    cp = tmp_path / "bad.db"
    shutil.copy(svc.log.path, cp)
    c = sqlite3.connect(cp)
    c.execute("drop trigger audit_no_update")
    c.execute("update audit_entry set output_json='{\"reason\":\"tampered\"}' where seq=(select min(seq) from audit_entry where kind='AGENT_STEP')")
    c.commit(); c.close()
    with pytest.raises(LogIntegrityError):
        replay(CASE, AuditLog(cp), tmp_path / "env")
