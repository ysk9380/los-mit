import sqlite3

import pytest

from loss_mit.graph.tools.letter_templates import pick_letter_type, render_letter


def test_letter_type_follows_the_outcome_and_missing_items():
    assert pick_letter_type("RECOMMENDED", False) == "OFFER"
    assert pick_letter_type("RECOMMENDED", True) == "REQUEST_ITEMS"
    assert pick_letter_type("NO_RETENTION_OPTION", False) == "DENIAL_NOTICE"
    assert pick_letter_type("CANNOT_DECIDE", False) == "CANNOT_DECIDE_NOTICE"
    assert pick_letter_type("OUT_OF_SCOPE", False) == "CANNOT_DECIDE_NOTICE"


def test_offer_figures_are_copied_from_terms_and_marked_draft():
    terms = [{"name": "post_workout_payment", "value": "2031.91"}, {"name": "modified_rate", "value": "0.0525"}]
    out = render_letter("OFFER", "C1", "123", "FLEX_MOD", "FNMA 2026.01", terms, [], None)
    assert "DRAFT. NOT SENT" in out["body"] and "2031.91" in out["body"] and "0.0525" in out["body"]
    assert out["figures"] == {"post_workout_payment": "2031.91", "modified_rate": "0.0525"}


def test_request_letter_lists_exactly_the_items():
    out = render_letter("REQUEST_ITEMS", "C1", "123", None, None, [], ["IRS_4506C", "PAYSTUB_2"], None)
    assert out["body"].count("  - ") == 2 and "Irs 4506C" in out["body"] and "Paystub 2" in out["body"]
    assert out["figures"] == {}


def test_denial_and_cannot_decide_letters_carry_no_figures():
    for t in ("DENIAL_NOTICE", "CANNOT_DECIDE_NOTICE"):
        out = render_letter(t, "C1", "123", None, "FNMA 2026.01", [{"name": "x", "value": "9.99"}], [], "missing input")
        assert "9.99" not in out["body"] and out["figures"] == {}


def test_a_letter_figure_that_differs_from_the_terms_is_refused_and_a_sent_status_is_impossible(tmp_path):
    from loss_mit.workflow.store import WorkflowStore
    st = WorkflowStore(tmp_path / "w.db")
    st.create_run("C1", {})
    st.save_draft("C1", 1, "RECOMMENDED", "O", [{"name": "pi", "value": "100.00", "rule_id": "R", "rule_set_version": "v"}],
                  [], [], "d", False, {})
    with pytest.raises(ValueError):
        st.save_letter("C1", 1, "OFFER", "b", {"pi": "100.01"})
    st.save_letter("C1", 1, "OFFER", "b", {"pi": "100.00"})
    with pytest.raises(sqlite3.DatabaseError):
        st._x("update draft_letter set status='SENT'")
