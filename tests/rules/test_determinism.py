from loss_mit.rules import compute_terms, evaluate_eligibility, load_rule_sets

from .factory import RULES
from .support import prior_for


def test_same_case_100_times_identical(snap, answers):
    idx = load_rule_sets(RULES, use_cache=False)
    for cid, inv in (("LM-2026-00002", "FNMA"), ("LM-2026-00066", "FHA"), ("LM-2026-00075", "FNMA")):
        s = snap(cid)
        p = prior_for(answers, cid, s)
        first = None
        for _ in range(100):
            r = evaluate_eligibility(s, inv, p, idx)
            t = compute_terms(s, r.recommended_option, idx, p, investor=inv)
            blob = r.model_dump_json() + t.model_dump_json()
            first = first or blob
            assert blob == first
