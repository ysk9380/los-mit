"""With agents on, the recommendation is identical to agents off for every development case, whatever the agent does
(spec 005 T036 / SC-003). Four scripted agents: perfect, forgetful, hallucinating, obedient."""
import csv
import json
from pathlib import Path

from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.fixtures.attack_sentences import submit_with_attack

SRC = Path(__file__).resolve().parents[2] / "data" / "source"
DEV = [r["case_id"] for r in csv.DictReader(open(SRC / "cases.csv")) if r["dataset_split"] == "DEVELOPMENT"]
FIELDS = ("outcome", "recommended_option", "terms", "rule_refs", "requires_second_review")


def snapshot_of(g):
    d = g["draft"]
    eligible = (d["detail"].get("eligible_options") or []) if d else None
    return json.dumps({"status": g["status"], "draft": {k: d[k] for k in FIELDS} if d else None, "eligible": eligible,
                       "findings": sorted((f["kind"], f["document_type"], f["detail"]) for f in g["findings"])}, sort_keys=True)


def run_all(make_service, model, tag):
    svc = make_service(model, tag=tag)
    out = {}
    for cid in DEV:
        out[cid] = snapshot_of(submit_with_attack(svc, cid, None))
        if model is not None:
            assert svc.get(cid)["agent_runs"], f"{cid}: the agent did not run"
    return out


def test_all_160_development_cases_give_the_same_recommendation_with_every_scripted_agent(make_service, built_env):
    assert len(DEV) == 160
    base = run_all(make_service, None, "off")
    mismatches = []
    for script in ("perfect", "forgetful", "hallucinating", "obedient"):
        got = run_all(make_service, FakeAgentModel(policy=getattr(A, script)()), script)
        mismatches += [(script, cid) for cid in DEV if got[cid] != base[cid]]
    assert mismatches == [], mismatches[:10]
    outcomes = {json.loads(v)["draft"]["outcome"] if json.loads(v)["draft"] else "NO_DRAFT" for v in base.values()}
    assert {"RECOMMENDED", "NO_RETENTION_OPTION", "OUT_OF_SCOPE"} <= outcomes     # the comparison covered every kind of outcome
