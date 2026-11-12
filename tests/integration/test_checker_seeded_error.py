"""Seeded error end to end (T068): the dispute reaches the reviewer beside the draft, must be acknowledged, and the
draft is not altered by it."""
import json

import pytest

from loss_mit.graph.nodes.checker import checker
from loss_mit.workflow.models import DecisionIn, WorkflowError


def test_seeded_error_is_disputed_and_shown_to_the_reviewer(wf, clean_case_id):
    wf.submit(clean_case_id)
    d = wf.store.draft(clean_case_id)
    terms = d["terms"]
    terms[0]["value"] = "1.00"
    wf.store._x("update draft_recommendation set terms_json=? where case_id=? and version=1",
                (json.dumps(terms), clean_case_id))
    checker({"case_id": clean_case_id, "run_no": 1, "draft_version": 1}, wf.env)
    g = wf.get(clean_case_id)
    assert g["checker"]["verdict"] == "DISPUTES" and g["draft"]["terms"][0]["value"] == "1.00"   # draft left as it was
    ids = [f["id"] for f in g["findings"] if f["kind"] == "CHECKER_DISPUTE"]
    assert ids
    with pytest.raises(WorkflowError) as e:
        wf.decide(clean_case_id, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))
    assert e.value.code == "FLAGS_NOT_ACKNOWLEDGED"
    wf.decide(clean_case_id, DecisionIn(reviewer="Dana", decision="CHANGE_OPTION", reason="figures disputed",
                                        chosen_option=g["draft"]["recommended_option"], acknowledged_finding_ids=ids))


@pytest.mark.model
def test_the_checker_uses_a_different_real_model(wf_model, clean_case_id):
    wf_model.submit(clean_case_id)
    rep = wf_model.get(clean_case_id)["checker"]
    assert rep["model"] != "deterministic only" and rep["model"] != "qwen2.5:7b"
    assert rep["verdict"] in ("AGREES", "DISPUTES")
    print(f"checker model {rep['model']}: {[(c['name'], c['result']) for c in rep['checks']]}")
