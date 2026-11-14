import json


def test_clean_case_reaches_awaiting_review(wf, clean_case_id):
    out = wf.submit(clean_case_id)
    assert out["status"] == "AWAITING_REVIEW"
    got = wf.get(clean_case_id)
    d = got["draft"]
    assert d["status"] == "DRAFT" and d["outcome"] in ("RECOMMENDED", "NO_RETENTION_OPTION", "CANNOT_DECIDE")
    assert got["status"] != "FINAL" and got["final_outcome"] is None
    for t in d["terms"]:
        assert t["rule_id"] and t["rule_set_version"] and t["unverified"] is True
    kinds = [e["kind"] for e in wf.log.entries(clean_case_id)]
    assert kinds.count("INTERRUPT") == 1 and "NODE_START" in kinds
    nodes = {e["node"] for e in wf.log.entries(clean_case_id, kind="NODE_END")}
    assert {"intake", "documents", "hardship_income", "options"} <= nodes
    tools = {e["name"] for e in wf.log.entries(clean_case_id, kind="TOOL_CALL")}
    assert {"evaluate_eligibility", "get_case_snapshot"} <= tools


def test_clean_case_draft_recommends_with_citations(wf, clean_case_id):
    wf.submit(clean_case_id)
    d = wf.get(clean_case_id)["draft"]
    assert d["outcome"] == "RECOMMENDED", d["detail"]
    assert d["recommended_option"] and d["terms"] and d["citations"] and d["rule_refs"]


def test_same_case_twice_gives_identical_draft(wf, clean_case_id, built_env, tmp_path, monkeypatch):
    wf.submit(clean_case_id)
    a = wf.get(clean_case_id)["draft"]
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from tests.fixtures.agents_env import make_env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    monkeypatch.setenv("LOSS_MIT_WORKFLOW_DIR", str(tmp_path / "second"))
    env = make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()))
    svc = CaseWorkflowService(env, str(S.checkpoint_db_path()))
    svc.submit(clean_case_id)
    b = svc.get(clean_case_id)["draft"]
    svc.close()
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_clean_case_has_a_draft_offer_letter_with_engine_figures(wf, clean_case_id):
    wf.submit(clean_case_id)
    g = wf.get(clean_case_id)
    assert [x["letter_type"] for x in g["letters"]] == ["OFFER"] and g["letters"][0]["status"] == "DRAFT"
    for t in g["draft"]["terms"]:
        assert str(t["value"]) in g["letters"][0]["body"]
    assert "NOT SENT" in g["letters"][0]["body"]
