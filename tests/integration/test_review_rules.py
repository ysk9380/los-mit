"""Spec 003 User Story 2: nothing is final without a named reviewer; every denial needs a second, different one."""
import threading

import pytest
from fastapi.testclient import TestClient
from langgraph.types import Command

from loss_mit.api.app import create_app
from loss_mit.workflow.models import DecisionIn, WorkflowError


def decision(reviewer="Reviewer A", stage="FIRST", decision="ACCEPT", reason="Figures match the record.", **kw):
    return DecisionIn(reviewer=reviewer, stage=stage, decision=decision, reason=reason, **kw)


def ready(wf, case_id):
    wf.submit(case_id)
    if wf.get(case_id)["status"] == "AWAITING_DOCUMENTS":
        wf.resume(case_id, "intake-clerk-1", True)
    return wf.get(case_id)


def ack_ids(g):
    return [f["id"] for f in g["findings"] if f["requires_ack"]]


def refused(wf, case_id, d):
    with pytest.raises(WorkflowError) as e:
        wf.decide(case_id, d)
    return e.value


def test_accept_with_a_name_is_final_and_recorded(wf, clean_case_id):
    ready(wf, clean_case_id)
    out = wf.decide(clean_case_id, decision(reviewer="Dana Reviewer"))
    assert out["status"] == "FINAL" and out["final_outcome"].startswith("OPTION:")
    r = wf.get(clean_case_id)["reviews"][0]
    assert r["reviewer"] == "Dana Reviewer" and r["reason"] and r["created_at"] and r["stage"] == "FIRST"


def test_denial_goes_to_second_review_and_same_name_is_refused(wf, denial_case_id):
    ready(wf, denial_case_id)
    assert wf.decide(denial_case_id, decision(reviewer="Alice")).get("status") == "AWAITING_SECOND_REVIEW"
    for same in ("Alice", " alice ", "ALICE"):
        e = refused(wf, denial_case_id, decision(reviewer=same, stage="SECOND"))
        assert e.code == "SAME_REVIEWER" and e.http == 403
    assert wf.get(denial_case_id)["status"] == "AWAITING_SECOND_REVIEW"
    assert wf.decide(denial_case_id, decision(reviewer="Bob", stage="SECOND")).get("status") == "FINAL"
    assert wf.get(denial_case_id)["final_outcome"] == "DENIED"


def test_second_reviewer_disagreeing_sends_it_back_with_both_opinions(wf, denial_case_id):
    ready(wf, denial_case_id)
    wf.decide(denial_case_id, decision(reviewer="Alice"))
    out = wf.decide(denial_case_id, decision(reviewer="Bob", stage="SECOND", decision="REJECT", reason="disagree"))
    assert out["status"] == "AWAITING_REVIEW"
    rows = wf.get(denial_case_id)["reviews"]
    assert [(r["stage"], r["reviewer"]) for r in rows] == [("FIRST", "Alice"), ("SECOND", "Bob")]
    assert wf.get(denial_case_id)["round"] == 2
    # a new first reviewer in round 2 can decide again
    assert wf.decide(denial_case_id, decision(reviewer="Carol")).get("status") == "AWAITING_SECOND_REVIEW"


@pytest.mark.parametrize("name", ["", "   ", "System", " CHECKER "])
def test_blank_and_reserved_names_are_refused(wf, clean_case_id, name):
    ready(wf, clean_case_id)
    e = refused(wf, clean_case_id, decision(reviewer=name))
    assert e.code in ("REVIEWER_REQUIRED", "REVIEWER_RESERVED") and e.http == 422
    assert wf.get(clean_case_id)["status"] == "AWAITING_REVIEW" and wf.get(clean_case_id)["reviews"] == []


def test_no_route_to_final_without_a_decision(wf, clean_case_id):
    g = ready(wf, clean_case_id)
    # direct write is refused by the database
    with pytest.raises(WorkflowError):
        wf.store.update_run(clean_case_id, status="FINAL")
    # a resume with no stored decision keeps the case in review
    wf._invoke(clean_case_id, 1, Command(resume={"stage": "FIRST"}))
    wf._invoke(clean_case_id, 1, Command(resume={"stage": "FIRST"}))
    assert wf.get(clean_case_id)["status"] == "AWAITING_REVIEW"
    # wrong stage, wrong state
    assert refused(wf, clean_case_id, decision(stage="SECOND")).code == "WRONG_STATE"
    wf.decide(clean_case_id, decision())
    assert refused(wf, clean_case_id, decision(reviewer="Someone Else")).code == "WRONG_STATE"
    refusals = [e["name"] for e in wf.log.entries(clean_case_id, kind="REFUSAL")]
    assert refusals.count("decide") >= 2


def test_stale_draft_cannot_be_accepted(wf, clean_case_id):
    ready(wf, clean_case_id)
    out = wf.upload(clean_case_id, {"document_type": "BANK_STATEMENT_M1", "document_date": "2026-09-20",
                                    "received_date": "2026-10-01", "ocr_confidence": 0.95,
                                    "extracted_fields": {"avg_monthly_deposits": 1.0, "page_citation": "p1"}})
    assert out["case_status"] == "NEEDS_RERUN"
    assert refused(wf, clean_case_id, decision()).code == "DRAFT_STALE"
    wf.rerun(clean_case_id)
    assert wf.get(clean_case_id)["status"] == "AWAITING_REVIEW"
    assert wf.decide(clean_case_id, decision()).get("status") == "FINAL"


def test_open_flags_must_be_acknowledged(wf, ack_case_id):
    g = ready(wf, ack_case_id)
    ids = ack_ids(g)
    assert ids
    e = refused(wf, ack_case_id, decision())
    assert e.code == "FLAGS_NOT_ACKNOWLEDGED" and set(e.detail["finding_ids"]) == set(ids)
    out = wf.decide(ack_case_id, decision(acknowledged_finding_ids=ids))
    assert out["status"] in ("FINAL", "AWAITING_SECOND_REVIEW")


def test_change_option_must_be_an_option_the_engine_found_eligible(wf, clean_case_id):
    ready(wf, clean_case_id)
    e = refused(wf, clean_case_id, decision(decision="CHANGE_OPTION", chosen_option="NOT_A_REAL_OPTION"))
    assert e.code == "OPTION_NOT_ELIGIBLE" and e.http == 422
    eligible = wf.get(clean_case_id)["draft"]["detail"]["eligible_options"]
    out = wf.decide(clean_case_id, decision(decision="CHANGE_OPTION", chosen_option=eligible[-1]))
    assert out["final_outcome"] == f"OPTION:{eligible[-1]}"


def test_reject_denies_and_needs_a_second_reviewer(wf, clean_case_id):
    ready(wf, clean_case_id)
    assert wf.decide(clean_case_id, decision(decision="REJECT", reason="not suitable")).get("status") \
        == "AWAITING_SECOND_REVIEW"


def test_concurrent_decisions_only_one_wins(wf, clean_case_id):
    ready(wf, clean_case_id)
    client = TestClient(create_app(wf))
    codes = []

    def post(name):
        r = client.post(f"/cases/{clean_case_id}/decision", json={
            "reviewer": name, "stage": "FIRST", "decision": "ACCEPT", "reason": "ok", "acknowledged_finding_ids": []})
        codes.append(r.status_code)
    ts = [threading.Thread(target=post, args=(n,)) for n in ("Alice", "Bob")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(codes) == [200, 409]
    assert len(wf.get(clean_case_id)["reviews"]) == 1
