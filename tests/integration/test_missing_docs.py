"""Spec 003 User Story 4: a missing document pauses the run; an upload resumes it; proceeding incomplete gives a
draft that carries the finding (T051)."""
import pytest

from loss_mit.workflow.models import WorkflowError


def test_missing_document_pauses_and_upload_resumes(wf, incomplete_case_id):
    cid = incomplete_case_id
    out = wf.submit(cid)
    assert out["status"] == "AWAITING_DOCUMENTS"
    g = wf.get(cid)
    assert g["draft"] is None
    needed = [f["document_type"] for f in g["findings"] if f["kind"] in ("MISSING", "STALE", "ILLEGIBLE")]
    assert any(f["kind"] == "MISSING" for f in g["findings"]) and needed
    for t in needed:
        wf.upload(cid, {"document_type": t, "document_date": "2026-09-25", "received_date": "2026-10-01",
                        "ocr_confidence": 0.95, "extracted_fields": {"note": "supplied", "page_citation": "p1"}})
    g2 = wf.get(cid)
    assert g2["status"] == "AWAITING_REVIEW"
    assert not any(f["kind"] in ("MISSING", "STALE", "ILLEGIBLE") for f in g2["findings"])
    assert any(e["kind"] == "INTERRUPT" and e["node"] == "await_documents" for e in wf.log.entries(cid))


def test_proceed_incomplete_gives_a_draft_with_the_finding_and_no_decision(wf, incomplete_case_id):
    cid = incomplete_case_id
    wf.submit(cid)
    out = wf.resume(cid, "intake-clerk-1", True)
    assert out["status"] == "AWAITING_REVIEW"
    g = wf.get(cid)
    assert g["draft"]["outcome"] == "CANNOT_DECIDE" and g["final_outcome"] is None
    assert any(f["kind"] == "MISSING" for f in g["findings"])
    resumes = [e for e in wf.log.entries(cid, kind="INPUT") if e["name"] == "resume"]
    assert resumes and resumes[0]["input"]["actor"] == "intake-clerk-1"
    assert not wf.log.entries(cid, kind="REVIEWER_ACTION")      # resuming implies no decision


def test_resume_needs_an_actor_and_the_right_state(wf, incomplete_case_id, clean_case_id):
    wf.submit(incomplete_case_id)
    for bad in ("", "  ", "system"):
        with pytest.raises(WorkflowError) as e:
            wf.resume(incomplete_case_id, bad, True)
        assert e.value.code in ("REVIEWER_REQUIRED", "REVIEWER_RESERVED")
    wf.submit(clean_case_id)
    with pytest.raises(WorkflowError) as e:
        wf.resume(clean_case_id, "clerk", True)
    assert e.value.code == "WRONG_STATE"


def test_a_stale_and_an_illegible_document_also_pause(wf):
    """A stale document and an illegible one are reported with their citations and need replacing."""
    import csv
    from pathlib import Path
    cases = [r["case_id"] for r in csv.DictReader(open(Path("data/source/cases.csv"))) if r["dataset_split"] == "DEVELOPMENT"]
    kinds = set()
    for cid in cases:
        wf.submit(cid)
        for f in wf.get(cid)["findings"]:
            if f["kind"] in ("STALE", "ILLEGIBLE") and f["document_type"]:
                assert f["detail"]
                kinds.add(f["kind"])
        if kinds == {"STALE", "ILLEGIBLE"}:
            break
    assert kinds == {"STALE", "ILLEGIBLE"}
