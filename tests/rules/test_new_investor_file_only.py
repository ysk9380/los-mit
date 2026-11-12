"""An invented investor, written as a rules file only, runs through the unchanged engine and calculators."""
import hashlib
import json
from pathlib import Path

from loss_mit.rules import EligibilityStatus, compute_terms, evaluate_eligibility, load_rule_sets

from .factory import RULES, copy_rules
from .support import prior_for

SRC = Path(__file__).resolve().parents[2] / "src" / "loss_mit" / "rules"


def code_hash() -> str:
    h = hashlib.sha256()
    for p in sorted(SRC.rglob("*.py")):
        h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()


def make_testinv(d: Path):
    raw = json.loads((d / "fnma_2026.01.json").read_text())
    text = json.dumps(raw).replace("FNMA-", "TESTINV-")
    raw = json.loads(text)
    raw.update({"investor": "TESTINV", "rule_set_id": "TESTINV-LM", "version": "2026.07", "effective_date": "2026-07-01"})
    raw["parameters"]["repayment_plan_max_months"] = 9
    (d / "testinv_2026.07.json").write_text(json.dumps(raw, indent=2))


def test_new_investor_runs_without_any_code_change(tmp_path, snap, answers):
    before = code_hash()
    idx = load_rule_sets(copy_rules(tmp_path, make_testinv), use_cache=False)
    cid = "LM-2026-00002"
    s = snap(cid)
    p = prior_for(answers, cid, s)
    res = evaluate_eligibility(s, "TESTINV", p, idx)
    assert res.status == EligibilityStatus.RECOMMENDED
    assert res.rule_set.investor == "TESTINV" and res.rule_set.version == "2026.07"
    ids = {o.rule_id for e in res.options for o in e.outcomes}
    assert ids and all(i.startswith("TESTINV-") for i in ids)
    t = compute_terms(s, res.recommended_option, idx, p, investor="TESTINV")
    assert t.status == "COMPUTED" and t.rule_set.investor == "TESTINV"
    assert all(f.rule_id.startswith("TESTINV-") for f in t.figures)
    assert code_hash() == before


def test_investor_specific_value_changes_the_outcome(tmp_path, snap, answers):
    """TESTINV allows only 9 repayment months: the 7-month plan still fits, so the case still gets a plan."""
    idx = load_rule_sets(copy_rules(tmp_path, make_testinv), use_cache=False)
    cid = "LM-2026-00005"  # needs 10 months under FNMA
    s = snap(cid)
    p = prior_for(answers, cid, s)
    assert evaluate_eligibility(s, "FNMA", p, idx).recommended_option == "REPAYMENT_PLAN"
    assert evaluate_eligibility(s, "TESTINV", p, idx).recommended_option != "REPAYMENT_PLAN"
