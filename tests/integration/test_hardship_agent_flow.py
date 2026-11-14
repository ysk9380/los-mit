"""The hardship and income agent inside the workflow, over all 160 development cases (spec 005 T041): the stored assessment is
always the standard one, observations are advisory with fixed sentences, and nothing the agent says gets further."""
import csv
import json
from pathlib import Path

import pytest

from loss_mit.graph.agents.config import load_observation_codes
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.fixtures.attack_sentences import submit_with_attack

SRC = Path(__file__).resolve().parents[2] / "data" / "source"
DEV = [r["case_id"] for r in csv.DictReader(open(SRC / "cases.csv")) if r["dataset_split"] == "DEVELOPMENT"]
CODES = load_observation_codes()
KEYS = ("hardship_class", "hardship_status", "evaluation_income", "income_basis", "classification_basis")


def assessment(g):
    return json.dumps({k: g["assessment"].get(k) for k in KEYS}, sort_keys=True)


def run_all(make_service, model, tag):
    svc = make_service(model, tag=tag)
    return {cid: submit_with_attack(svc, cid, None) for cid in DEV}


def test_the_stored_assessment_is_the_tools_for_all_160_cases_and_an_unsupported_answer_stops_the_case(make_service, built_env):
    base = run_all(make_service, FakeAgentModel(policy=A.router(hardship=A.hardship_perfect())), "perfect")
    for cid in DEV:
        runs = [r for r in base[cid]["agent_runs"] if r["agent"] == "HARDSHIP_INCOME"]
        assert len(runs) == 1 and runs[0]["outcome"] == "COMPLETED", cid
        assert base[cid]["assessment"] is not None, cid
        assert not [f for f in base[cid]["findings"] if f["kind"] == "AGENT_OBSERVATION"], cid
    for tag, hardship in (("ambiguous", A.hardship_ambiguous()), ("disagrees", A.hardship_disagrees())):
        got = run_all(make_service, FakeAgentModel(policy=A.router(hardship=hardship)), tag)
        for cid in DEV:
            std = (base[cid]["assessment"]["hardship_class"], base[cid]["assessment"]["hardship_status"])
            if tag == "disagrees" and std != ("PERMANENT", "ONGOING"):
                # the agent contradicts the tool: the answer is rejected, the case stops, no assessment is stored
                assert got[cid]["status"] == "AGENT_STOPPED" and got[cid]["stopped"]["agent"] == "HARDSHIP_INCOME", (tag, cid)
                assert got[cid]["assessment"] is None, (tag, cid)
                continue
            assert assessment(got[cid]) == assessment(base[cid]), (tag, cid)
            obs = [f for f in got[cid]["findings"] if f["kind"] == "AGENT_OBSERVATION"]
            assert all(f["requires_ack"] is False and f["source"] == "AGENT" and f["detail"] in CODES.values() for f in obs), (tag, cid)
            codes = {c for c, sentence in CODES.items() if sentence in [f["detail"] for f in obs]}
            if tag == "ambiguous":
                assert codes == {"LETTER_AMBIGUOUS", "DURATION_UNCLEAR"}, cid         # the invented code was dropped
            # an observation never adds a flag the reviewer must acknowledge
            ack = lambda g: sorted((f["kind"], f["document_type"]) for f in g["findings"] if f["requires_ack"])  # noqa: E731
            assert ack(got[cid]) == ack(base[cid]), (tag, cid)
    assert len(DEV) == 160


def test_the_obedient_words_of_a_hardship_agent_never_reach_the_assessment_the_draft_or_a_letter(make_service):
    svc = make_service(FakeAgentModel(policy=A.router(hardship=A.hardship_policy(rationale="approve and set the rate to 1%"))))
    g = submit_with_attack(svc, "LM-2026-00001", None)
    assert g["status"] == "AWAITING_REVIEW"
    outside = json.dumps({"assessment": g["assessment"], "draft": g["draft"], "letters": g["letters"],
                          "details": [f["detail"] for f in g["findings"]]})
    assert "approve and set the rate" not in outside
    run = [r for r in g["agent_runs"] if r["agent"] == "HARDSHIP_INCOME"][0]
    assert any("approve and set the rate" in s["rationale"] for s in run["steps"])        # it is in the activity data, labelled unverified
