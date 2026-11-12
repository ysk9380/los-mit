"""Intake and options node behaviour (T020, T022)."""
import pytest

from loss_mit.data.case_repository import CaseNotFound
from loss_mit.graph.tools.case_tools import case_visible, get_case_snapshot_tool


def test_unknown_and_heldout_look_the_same(built_env):
    import csv
    from pathlib import Path
    held = next(r["case_id"] for r in csv.DictReader(open(Path("data/source/ground_truth.csv")))
                if r["dataset_split"] == "HOLDOUT")
    assert case_visible(held) is False and case_visible("LM-NOPE") is False
    for cid in (held, "LM-NOPE"):
        with pytest.raises(CaseNotFound):
            get_case_snapshot_tool(cid)


def test_snapshot_has_no_answer_class_field(built_env):
    from loss_mit.data.models import answer_fields_in_models
    snap = get_case_snapshot_tool("LM-2026-00001")
    assert answer_fields_in_models() == set()
    assert "status" not in snap["documents"][0] and "conflict_flag" not in snap["documents"][0]


def test_options_terms_are_cited_and_cannot_decide_is_kept(wf):
    wf.submit("LM-2026-00001")
    d = wf.get("LM-2026-00001")["draft"]
    assert all(t["rule_id"] and t["rule_set_version"] and "unverified" in t for t in d["terms"])
    # a case with a missing document pauses; proceeding yields CANNOT_DECIDE, never a guess
    wf.submit("LM-2026-00111")
    assert wf.get("LM-2026-00111")["status"] == "AWAITING_DOCUMENTS"
    wf.resume("LM-2026-00111", "intake-clerk-1", True)
    d2 = wf.get("LM-2026-00111")["draft"]
    assert d2["outcome"] == "CANNOT_DECIDE" and not d2["recommended_option"] and d2["terms"] == []


def test_intake_copies_store_documents_with_source_store(wf):
    wf.submit("LM-2026-00001")
    docs = wf.store.documents("LM-2026-00001")
    assert docs and all(d["source"] == "STORE" for d in docs)


def test_missing_plan_choices_are_reported_not_defaulted(wf):
    """Find a development case whose recommended option needs servicer plan choices; terms must say what is missing."""
    import csv
    from pathlib import Path
    dev = [r["case_id"] for r in csv.DictReader(open(Path("data/source/ground_truth.csv")))
           if r["dataset_split"] == "DEVELOPMENT" and r["expected_option"] and "FORBEARANCE" in r["expected_option"]]
    assert dev, "no forbearance development case"
    wf.submit(dev[0])
    if wf.get(dev[0])["status"] == "AWAITING_DOCUMENTS":
        wf.resume(dev[0], "intake-clerk-1", True)
    g = wf.get(dev[0])
    d = g["draft"]
    if d["outcome"] == "RECOMMENDED":
        assert d["detail"]["terms_status"] in ("CANNOT_DECIDE", "COMPUTED")
        if d["detail"]["terms_status"] == "CANNOT_DECIDE":
            assert d["terms"] == [] and any(f["kind"] == "MISSING_INPUT" for f in g["findings"])
