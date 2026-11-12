import sqlite3

import pytest

from loss_mit.workflow.models import WorkflowError
from loss_mit.workflow.store import WorkflowStore


@pytest.fixture()
def st(tmp_path):
    s = WorkflowStore(tmp_path / "w.db")
    s.create_run("C1", {})
    return s


def _draft(st, outcome="RECOMMENDED", version=1):
    st.save_draft("C1", version, outcome, "OPT", [{"name": "pi", "value": "100.00", "rule_id": "R-1",
                                                 "rule_set_version": "2026.01"}], [], [], "d1",
                  outcome == "NO_RETENTION_OPTION", {})
    st.update_run("C1", draft_version=version)


def test_round_trips(st):
    st.upsert_document("C1", {"document_type": "PAYSTUB_1", "extracted_fields": {"a": 1}}, "STORE")
    assert st.documents("C1")[0]["extracted_fields"] == {"a": 1}
    st.replace_facts("C1", 1, [{"document_type": "PAYSTUB_1", "field": "a", "value": 1, "page_citation": "p1"}])
    assert st.facts("C1", 1)[0]["page_citation"] == "p1"
    f = st.replace_findings("C1", 1, [{"kind": "MISSING", "detail": "x", "requires_ack": True}])
    assert f[0]["id"] == "F-1" and st.findings("C1", 1)[0]["requires_ack"] is True
    st.save_assessment("C1", 1, {"k": "v"})
    assert st.assessment("C1", 1) == {"k": "v"}
    _draft(st)
    assert st.draft("C1")["terms"][0]["rule_id"] == "R-1"
    st.replace_deadlines("C1", 1, [{"name": "ack", "status": "UPCOMING"}])
    assert st.deadlines("C1", 1)[0]["name"] == "ack"
    rid = st.save_checker_report("C1", 1, "m", "AGREES", [], {"keys": []})
    assert st.checker_report("C1", 1)["id"] == rid


def test_duplicate_run_refused(st):
    with pytest.raises(WorkflowError) as e:
        st.create_run("C1", {})
    assert e.value.code == "RUN_EXISTS"


def test_duplicate_stage_decision_refused(st):
    _draft(st)
    st.record_decision("C1", 1, 1, "FIRST", "A", "ACCEPT", None, "ok", [])
    with pytest.raises(WorkflowError) as e:
        st.record_decision("C1", 1, 1, "FIRST", "B", "ACCEPT", None, "ok", [])
    assert e.value.code == "STATE_CHANGED"


def test_blank_reviewer_or_reason_refused(st):
    _draft(st)
    for rev, reason in (("  ", "ok"), ("A", " ")):
        with pytest.raises(WorkflowError):
            st.record_decision("C1", 1, 1, "FIRST", rev, "ACCEPT", None, reason, [])


def test_term_without_rule_id_refused(st):
    with pytest.raises(ValueError):
        st.save_draft("C1", 1, "RECOMMENDED", "O", [{"name": "pi", "value": "1", "rule_id": "",
                                                     "rule_set_version": "v"}], [], [], "d", False, {})


def test_letter_status_and_figure_checks(st):
    _draft(st)
    st.save_letter("C1", 1, "OFFER", "body", {"pi": "100.00"})
    with pytest.raises(ValueError):
        st.save_letter("C1", 1, "OFFER", "body", {"pi": "101.00"})
    with pytest.raises(sqlite3.DatabaseError):
        st._x("insert into draft_letter(case_id,draft_version,letter_type,body,figures_json,status) "
              "values ('C1',1,'OFFER','b','{}','SENT')")


def test_final_refused_without_decision(st):
    _draft(st)
    with pytest.raises(WorkflowError):
        st.update_run("C1", status="FINAL")


def test_final_allowed_with_first_decision_on_non_denial(st):
    _draft(st)
    st.record_decision("C1", 1, 1, "FIRST", "A", "ACCEPT", None, "ok", [])
    st.update_run("C1", status="FINAL")
    assert st.get_run("C1")["status"] == "FINAL"


def test_denial_needs_second_reviewer_who_is_different(st):
    _draft(st, "NO_RETENTION_OPTION")
    st.record_decision("C1", 1, 1, "FIRST", "Alice", "ACCEPT", None, "deny", [])
    with pytest.raises(WorkflowError):
        st.update_run("C1", status="FINAL")
    st.record_decision("C1", 1, 1, "SECOND", " alice ", "ACCEPT", None, "agree", [])
    with pytest.raises(WorkflowError):
        st.update_run("C1", status="FINAL")  # same person, different spacing and case
    st._x("delete from reviewer_decision where stage='SECOND'")
    st.record_decision("C1", 1, 1, "SECOND", "Bob", "ACCEPT", None, "agree", [])
    st.update_run("C1", status="FINAL")


def test_final_refused_on_stale_draft(st):
    _draft(st)
    st.record_decision("C1", 1, 1, "FIRST", "A", "ACCEPT", None, "ok", [])
    st.set_draft_status("C1", 1, "STALE")
    with pytest.raises(WorkflowError):
        st.update_run("C1", status="FINAL")
