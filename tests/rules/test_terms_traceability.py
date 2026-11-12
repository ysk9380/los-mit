import json
from decimal import Decimal

from loss_mit.rules import compute_terms, evaluate_eligibility, load_rule_sets
from loss_mit.rules.results import Terms

from .factory import RULES
from .support import prior_for

IDX = load_rule_sets(RULES, use_cache=False)


def terms_for(snap, answers, cid, inv, option=None):
    s = snap(cid)
    p = prior_for(answers, cid, s)
    option = option or evaluate_eligibility(s, inv, p, IDX).recommended_option
    return compute_terms(s, option, IDX, p, investor=inv), s


def test_every_figure_cites_rule_version_method_and_inputs(snap, answers):
    for cid, inv in (("LM-2026-00075", "FNMA"), ("LM-2026-00066", "FHA"), ("LM-2026-00002", "FNMA"),
                     ("LM-2026-00010", "FNMA"), ("LM-2026-00001", "FHA")):
        t, _ = terms_for(snap, answers, cid, inv)
        assert t.status == "COMPUTED" and t.figures
        for f in t.figures:
            assert f.rule_id and f.rule_id.startswith(inv + "-"), (cid, f.name)
            assert f.rule_set.version and f.method and f.formula_ref
            assert f.inputs_used, (cid, f.name)
        assert t.rule_set.investor == inv and t.unverified is True


def test_no_float_in_any_result(snap, answers):
    t, _ = terms_for(snap, answers, "LM-2026-00075", "FNMA")
    for f in t.figures:
        assert not isinstance(f.value, float)
        assert not any(isinstance(v, float) for v in f.inputs_used.values())
    for line in t.schedule:
        assert not isinstance(line.amount, float)
    json.loads(t.model_dump_json())  # serialisable
    assert Terms.model_validate_json(t.model_dump_json()).option == t.option


def test_modification_payment_can_be_recomputed_by_hand_from_inputs_used(snap, answers):
    t, _ = terms_for(snap, answers, "LM-2026-00075", "FNMA")
    pi = t.figure("post_mod_pi")
    ib = Decimal(str(pi.inputs_used["interest_bearing_upb"]))
    rate = Decimal(str(pi.inputs_used["modified_rate"]))
    n = int(pi.inputs_used["term_months"])
    r = rate / 12
    by_hand = ib * r / (1 - (1 + r) ** (-n))
    assert abs(by_hand - pi.value) <= Decimal("0.005")


def test_repayment_plan_figures_recompute(snap, answers):
    t, _ = terms_for(snap, answers, "LM-2026-00002", "FNMA")
    inst = t.figure("repayment_installment")
    assert abs(Decimal(str(inst.inputs_used["total_arrearage"])) / Decimal(str(inst.inputs_used["plan_months"])) - inst.value) <= Decimal("0.005")
    total = t.figure("plan_total_payment")
    assert total.value == Decimal(str(total.inputs_used["current_piti"])) + Decimal(str(total.inputs_used["repayment_installment"]))
