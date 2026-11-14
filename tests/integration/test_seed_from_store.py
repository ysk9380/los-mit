"""Borrower-opened runs seed nothing from the store (spec 004, research R3). Only attached documents count."""
import json
import shutil

import pytest

from loss_mit.audit.log import AuditLog
from loss_mit.audit.replay import replay
from loss_mit.graph import settings as S
from tests.fixtures.agents_env import make_env
from loss_mit.graph.prepared_documents import upload_body
from loss_mit.graph.service import CaseWorkflowService
from loss_mit.graph.tools.case_tools import get_case_snapshot_tool
from loss_mit.graph.tools.document_tools import required_documents
from loss_mit.workflow.store import WorkflowStore

REQ = S.load_required_docs().model_dump()


def required_for(case_id):
    snap = get_case_snapshot_tool(case_id)
    return snap, required_documents([ln.get("source_document") for ln in snap["income"]],
                                    snap["application"].get("hardship_reason_code"), REQ)


def comparable(g):
    d = g["draft"]
    return json.dumps({k: d[k] for k in ("outcome", "recommended_option", "terms", "citations", "rule_refs")}, sort_keys=True)


def test_unseeded_run_with_no_attachments_pauses_listing_every_required_type(wf, clean_case_id):
    _, required = required_for(clean_case_id)
    wf.submit(clean_case_id, seed_from_store=False)
    g = wf.get(clean_case_id)
    assert g["status"] == "AWAITING_DOCUMENTS" and g["draft"] is None
    assert sorted(f["document_type"] for f in g["findings"] if f["kind"] == "MISSING") == required
    assert wf.store.get_run(clean_case_id)["seed_from_store"] == 0


def test_seeded_runs_are_unchanged(wf, clean_case_id):
    wf.submit(clean_case_id)
    assert wf.get(clean_case_id)["status"] == "AWAITING_REVIEW"
    assert wf.store.get_run(clean_case_id)["seed_from_store"] == 1


def test_all_prepared_documents_attached_gives_the_same_draft_as_the_seeded_run(wf, clean_case_id, tmp_path, monkeypatch):
    snap, required = required_for(clean_case_id)
    wf.submit(clean_case_id, seed_from_store=False, documents=[upload_body(snap, t) for t in required])
    unseeded = wf.get(clean_case_id)
    assert unseeded["status"] == "AWAITING_REVIEW"
    monkeypatch.setenv("LOSS_MIT_WORKFLOW_DIR", str(tmp_path / "seeded"))
    env = make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()))
    other = CaseWorkflowService(env, str(S.checkpoint_db_path()))
    other.submit(clean_case_id)
    try:
        assert comparable(unseeded) == comparable(other.get(clean_case_id))
    finally:
        other.close()


def test_leaving_one_out_pauses_and_attaching_it_resumes(wf, clean_case_id):
    snap, required = required_for(clean_case_id)
    left_out = "BANK_STATEMENT_M2"
    assert left_out in required
    wf.submit(clean_case_id, seed_from_store=False,
              documents=[upload_body(snap, t) for t in required if t != left_out])
    g = wf.get(clean_case_id)
    assert g["status"] == "AWAITING_DOCUMENTS"
    assert [f["document_type"] for f in g["findings"] if f["kind"] == "MISSING"] == [left_out]
    wf.upload(clean_case_id, upload_body(snap, left_out))
    assert wf.get(clean_case_id)["status"] == "AWAITING_REVIEW"


def test_the_flag_and_documents_are_in_the_logged_submit_and_replay_matches(wf, clean_case_id, tmp_path):
    snap, required = required_for(clean_case_id)
    docs = [upload_body(snap, t) for t in required]
    wf.submit(clean_case_id, seed_from_store=False, documents=docs)
    sub = [e for e in wf.log.entries(clean_case_id, kind="INPUT") if e["name"] == "submit"][0]
    assert sub["input"]["seed_from_store"] is False and len(sub["input"]["documents"]) == len(docs)
    original = wf.get(clean_case_id)
    shutil.copy(wf.log.path, tmp_path / "log_only.db")
    res = replay(clean_case_id, AuditLog(tmp_path / "log_only.db"), tmp_path / "replay_env")
    assert res["matches"], res["differences"]
    assert comparable(res["rebuilt"]) == comparable(original)
