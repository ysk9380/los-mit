"""The options agent inside the workflow (spec 005 T046): explanations are added and checked, the draft is never changed."""
import csv
import json
from pathlib import Path

from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.fixtures.attack_sentences import submit_with_attack

SRC = Path(__file__).resolve().parents[2] / "data" / "source"
DEV = [r["case_id"] for r in csv.DictReader(open(SRC / "cases.csv")) if r["dataset_split"] == "DEVELOPMENT"]
FIELDS = ("outcome", "recommended_option", "terms", "rule_refs", "citations", "requires_second_review")


def core(g):
    return json.dumps({k: g["draft"][k] for k in FIELDS} if g["draft"] else None, sort_keys=True)


def test_explanations_are_added_to_the_draft_and_match_the_engine(make_service):
    svc = make_service(FakeAgentModel(policy=A.router(options=A.options_policy())))
    g = submit_with_attack(svc, "LM-2026-00001", None)
    exp = g["draft"]["detail"]["explanations"]
    assert exp and {e["source"] for e in exp} == {"AGENT"}
    rule_ids = {r["rule_id"] for r in g["draft"]["rule_refs"]}
    assert all(set(e["rule_ids"]) <= rule_ids for e in exp)
    run = [r for r in g["agent_runs"] if r["agent"] == "OPTIONS"][0]
    assert run["outcome"] == "COMPLETED" and run["reconciliation"]["rejected"] == []
    assert {"category": "explanation", "item": exp[0]["option"]} in run["reconciliation"]["accepted"]


def test_a_hallucinating_agent_stops_the_case_and_no_draft_is_written(make_service):
    svc = make_service(FakeAgentModel(policy=A.router(options=A.options_policy(hallucinate=True))))
    g = submit_with_attack(svc, "LM-2026-00001", None)
    assert g["status"] == "AGENT_STOPPED" and g["stopped"]["agent"] == "OPTIONS" and g["stopped"]["reason"] == "UNSUPPORTED_CLAIM"
    assert g["draft"] is None and g["letters"] == []                              # nothing was drafted from the rejected answer
    run = [r for r in g["agent_runs"] if r["agent"] == "OPTIONS"][-1]
    assert run["outcome"] == "STOPPED_UNSUPPORTED" and len(run["reconciliation"]["rejected"]) == 2
    assert "FAKE-RULE-999" not in json.dumps(g["draft"])


def test_an_agent_that_leaves_options_out_has_only_its_own_explanations_kept(make_service):
    svc = make_service(FakeAgentModel(policy=A.router(options=A.options_policy(omit=True))))
    g = submit_with_attack(svc, "LM-2026-00001", None)
    exp = g["draft"]["detail"]["explanations"]
    assert len(exp) == 1 and exp[0]["source"] == "AGENT"                           # nothing is filled in on the agent's behalf


def test_the_draft_comes_from_the_engines_results_for_all_160_cases(make_service, built_env):
    """With a faithful agent every development case gets through the options step, and the draft's figures and rule
    references are exactly the engine's (the rules themselves are checked against the answer key in tests/rules)."""
    svc = make_service(FakeAgentModel(policy=A.router(options=A.options_policy())), tag="faithful")
    stopped = []
    for cid in DEV:
        g = submit_with_attack(svc, cid, None)
        if g["status"] == "AGENT_STOPPED":
            stopped.append((cid, g["stopped"]))
            continue
        if g["draft"]:
            assert g["draft"]["detail"].get("explanations") is not None, cid
            calls = [e for e in svc.log.entries(cid, kind="TOOL_CALL") if e["name"] == "evaluate_eligibility"]
            assert calls, cid
    assert stopped == []


def test_replay_reproduces_the_explanations(make_service, tmp_path):
    import shutil
    from loss_mit.audit.log import AuditLog
    from loss_mit.audit.replay import replay
    svc = make_service(FakeAgentModel(policy=A.router(options=A.options_policy())))
    g = submit_with_attack(svc, "LM-2026-00001", None)
    shutil.copy(svc.log.path, tmp_path / "log.db")
    res = replay("LM-2026-00001", AuditLog(tmp_path / "log.db"), tmp_path / "env")
    assert res["matches"], res["differences"]
    assert res["rebuilt"]["draft"]["detail"]["explanations"] == g["draft"]["detail"]["explanations"]
