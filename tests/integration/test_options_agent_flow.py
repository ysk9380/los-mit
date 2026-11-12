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
    assert run["outcome"] == "COMPLETED" and run["reconciliation"]["replaced"] == []


def test_a_hallucinating_agent_has_its_explanation_replaced_by_a_templated_one(make_service):
    svc = make_service(FakeAgentModel(policy=A.router(options=A.options_policy(hallucinate=True))))
    g = submit_with_attack(svc, "LM-2026-00001", None)
    exp = g["draft"]["detail"]["explanations"]
    first = exp[0]
    assert first["source"] == "TEMPLATE" and "FAKE-RULE-999" not in json.dumps(exp) and "1234.56" not in json.dumps(exp)
    run = [r for r in g["agent_runs"] if r["agent"] == "OPTIONS"][0]
    assert run["reconciliation"]["replaced"]                                    # the replacement was recorded
    assert all(e["source"] == "AGENT" for e in exp[1:])                         # the other, faithful explanations were kept


def test_an_agent_that_leaves_options_out_gets_them_filled_in_by_template(make_service):
    svc = make_service(FakeAgentModel(policy=A.router(options=A.options_policy(omit=True))))
    g = submit_with_attack(svc, "LM-2026-00001", None)
    exp = g["draft"]["detail"]["explanations"]
    assert len(exp) >= 2 and exp[0]["source"] == "AGENT" and all(e["source"] == "TEMPLATE" for e in exp[1:])


def test_the_draft_is_identical_with_the_options_agent_on_or_off_for_all_160_cases(make_service, built_env):
    off = make_service(None, tag="off")
    base = {cid: core(submit_with_attack(off, cid, None)) for cid in DEV}
    for tag, pol in (("faithful", A.options_policy()), ("liar", A.options_policy(hallucinate=True))):
        svc = make_service(FakeAgentModel(policy=A.router(options=pol)), tag=tag)
        for cid in DEV:
            g = submit_with_attack(svc, cid, None)
            assert core(g) == base[cid], (tag, cid)
            if g["draft"]["outcome"] in ("RECOMMENDED", "NO_RETENTION_OPTION"):
                assert g["draft"]["detail"].get("explanations"), (tag, cid)
            assert "FAKE-RULE-999" not in json.dumps(g["draft"]), (tag, cid)


def test_replay_reproduces_the_explanations(make_service, tmp_path):
    import shutil
    from loss_mit.audit.log import AuditLog
    from loss_mit.audit.replay import replay
    svc = make_service(FakeAgentModel(policy=A.router(options=A.options_policy(hallucinate=True))))
    g = submit_with_attack(svc, "LM-2026-00001", None)
    shutil.copy(svc.log.path, tmp_path / "log.db")
    res = replay("LM-2026-00001", AuditLog(tmp_path / "log.db"), tmp_path / "env")
    assert res["matches"], res["differences"]
    assert res["rebuilt"]["draft"]["detail"]["explanations"] == g["draft"]["detail"]["explanations"]
