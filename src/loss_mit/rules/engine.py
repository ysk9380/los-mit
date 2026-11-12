"""Eligibility engine and terms. Pure functions: no I/O, no network, no model."""
from __future__ import annotations

from typing import Optional

from .calculators import METHODS
from .calculators.common import MissingFacts
from .expr import MISSING, Context, Unknown, collect_refs, evaluate
from .facts import PriorStepInputs, build_facts, scope_flags
from .loader import NoRuleSet, RuleSetIndex, load_rule_sets
from .results import (EligibilityResult, EligibilityStatus, Figure, Missing, OptionEvaluation, RuleOutcome,
                      RuleSetRef, ScheduleLine, Terms)
from .schema import Option, RuleSet


def _ref(rs: RuleSet) -> RuleSetRef:
    return RuleSetRef(investor=rs.investor, version=rs.version, effective_date=rs.effective_date.isoformat(),
                      verification_status=rs.verification.status)


def _cannot(reason: str, missing: list[Missing], flags: list[str], rs: Optional[RuleSet] = None,
            options: Optional[list[OptionEvaluation]] = None) -> EligibilityResult:
    return EligibilityResult(status=EligibilityStatus.CANNOT_DECIDE, cannot_decide_reason=reason, missing=missing,
                             options=options or [], scope_flags=flags, rule_set=_ref(rs) if rs else None,
                             unverified=True)


def _params_for(rs: RuleSet, option: Option) -> dict:
    return {arg: rs.parameters[pname] for arg, pname in option.calc.params.items()} if option.calc else {}


def run_method(rs: RuleSet, option_name: str, facts: dict):
    """Run an option's calculation method. Returns (CalcResult | None, missing names, reason)."""
    opt = rs.options[option_name]
    if opt.calc is None:
        return None, [], "option has no calculation"
    fn = METHODS[opt.calc.method]
    try:
        return fn(facts, _params_for(rs, opt), opt.calc.flags, rs.rounding), [], ""
    except MissingFacts as e:
        return None, e.names, e.reason


def _option_uses_calc_facts(rs: RuleSet, opt: Option) -> bool:
    for rid in opt.rules:
        w = rs.rule(rid).when
        if w and any(f.startswith("calc.") for f in collect_refs(w, "fact")):
            return True
    return False


def _eval_rule(rs: RuleSet, rule, ctx: Context):
    ctx.reads = {}
    r = evaluate(rule.when, ctx) if rule.when is not None else True
    unverified = rule.verification.status != "CONFIRMED" or rs.verification.status != "CONFIRMED"
    if isinstance(r, Unknown):
        out = RuleOutcome(rule_id=rule.rule_id, passed=None, description=rule.description,
                          reason=r.reason or "undecidable", inputs_used=dict(ctx.reads), rule_set=_ref(rs),
                          unverified=unverified)
        return out, r
    passed = bool(r)
    out = RuleOutcome(rule_id=rule.rule_id, passed=passed, description=rule.description,
                      reason="" if passed else f"failed: {rule.description}", inputs_used=dict(ctx.reads),
                      rule_set=_ref(rs), unverified=unverified)
    return out, None


def hierarchy_key(facts: dict) -> str:
    """The files key the hierarchy by class, and split TEMPORARY by status."""
    cls = facts["hardship_class"]
    if cls == "TEMPORARY":
        return f"TEMPORARY_{facts['hardship_status']}"
    return cls


def _prepare(case_snapshot, investor, prior, rule_sets):
    """Common front part. Returns (flags, rs, facts, early_result)."""
    flags = scope_flags(case_snapshot)
    idx = rule_sets or load_rule_sets()
    if investor not in idx.investors():
        return flags, None, None, _cannot("UNKNOWN_INVESTOR",
                                          [Missing(fact="investor", reason=f"no rules for {investor}")], flags)
    if prior.evaluation_date is None:
        return flags, None, None, _cannot("MISSING_INPUT", [Missing(fact="evaluation_date")], flags)
    try:
        rs = idx.in_effect(investor, prior.evaluation_date)
    except NoRuleSet as e:
        return flags, None, None, _cannot("NO_RULE_SET_IN_EFFECT", [Missing(fact="rule_set", reason=str(e))], flags)
    if "BANKRUPTCY_ACTIVE" in flags:
        return flags, rs, None, _cannot("OUT_OF_SCOPE",
                                        [Missing(fact="bankruptcy_status", reason="bankruptcy is out of scope")],
                                        flags, rs)
    facts = build_facts(case_snapshot, prior)
    gate = [Missing(fact=n, reason="supplied by an earlier step") for n in
            ("hardship_class", "hardship_status", "documents_complete") if facts.get(n) is MISSING]
    if gate:
        return flags, rs, facts, _cannot("MISSING_INPUT", gate, flags, rs)
    if facts["documents_complete"] is False:
        d = prior.document_findings
        items = [Missing(fact=f"document:{t}", reason=kind) for kind, ts in
                 (("missing", d.missing), ("stale", d.stale), ("illegible", d.illegible)) for t in ts]
        return flags, rs, facts, _cannot("DOCUMENTS_INCOMPLETE",
                                         items or [Missing(fact="documents_complete", reason="incomplete")], flags, rs)
    return flags, rs, facts, None


def evaluate_eligibility(case_snapshot, investor: str, prior: PriorStepInputs,
                         rule_sets: RuleSetIndex | None = None) -> EligibilityResult:
    flags, rs, facts, early = _prepare(case_snapshot, investor, prior, rule_sets)
    if early is not None:
        return early

    ctx = Context(facts, dict(rs.parameters), dict(rs.derived_facts))
    order = rs.evaluation_hierarchy.get(hierarchy_key(facts), [])
    all_rules = [r for r in rs.rules if r.option == "ALL"]

    evals: list[OptionEvaluation] = []
    undecided: dict[str, list[Missing]] = {}
    for rank, name in enumerate(order, start=1):
        opt = rs.options[name]
        if not opt.in_scope:
            evals.append(OptionEvaluation(option=name, in_scope=False, eligible=None, evaluated=False,
                                          hierarchy_rank=rank, note="not evaluated: out of scope (disposition)"))
            continue
        octx = ctx
        calc_missing: list[str] = []
        if _option_uses_calc_facts(rs, opt):
            res, calc_missing, _ = run_method(rs, name, facts)
            extra = dict(facts)
            if res is not None:
                for k, v in res.values().items():
                    extra[f"calc.{k}"] = v
            octx = Context(extra, dict(rs.parameters), dict(rs.derived_facts))
        outcomes: list[RuleOutcome] = []
        miss: list[Missing] = []
        rules = list(all_rules)
        for rid in opt.rules:
            r = rs.rule(rid)
            if r.option != "ALL":
                rules.append(r)
        seen: set[str] = set()
        for rule in rules:
            if rule.rule_id in seen:
                continue
            seen.add(rule.rule_id)
            out, unk = _eval_rule(rs, rule, octx)
            outcomes.append(out)
            if unk is not None:
                names = sorted(unk.missing)
                if calc_missing and (not names or all(n.startswith("calc.") for n in names)):
                    names = sorted(calc_missing)  # the calculation, not the rule, lacked these facts
                names = names or ["(see reason)"]
                for n in names:
                    miss.append(Missing(fact=n, rule_id=rule.rule_id, reason=unk.reason))
        if any(o.passed is False for o in outcomes):
            eligible = False
        elif any(o.passed is None for o in outcomes):
            eligible = None
        else:
            eligible = True
        evals.append(OptionEvaluation(option=name, eligible=eligible, hierarchy_rank=rank, outcomes=outcomes,
                                      note="undecidable" if eligible is None else ""))
        if eligible is None:
            undecided[name] = miss

    recommended = None
    for ev in evals:
        if not ev.in_scope:
            continue
        if ev.eligible is True:
            recommended = ev.option
            break
        if ev.eligible is None:
            return _cannot("MISSING_INPUT", undecided[ev.option], flags, rs, evals)
    unverified = rs.verification.status != "CONFIRMED" or any(o.unverified for ev in evals for o in ev.outcomes)
    if recommended:
        return EligibilityResult(status=EligibilityStatus.RECOMMENDED, recommended_option=recommended, options=evals,
                                 scope_flags=flags, rule_set=_ref(rs), unverified=unverified)
    return EligibilityResult(status=EligibilityStatus.NO_RETENTION_OPTION, options=evals, scope_flags=flags,
                             requires_second_reviewer=True, rule_set=_ref(rs), unverified=unverified,
                             disposition_referral=any(not e.in_scope for e in evals))


def compute_terms(case_snapshot, option: str, rule_sets: RuleSetIndex | RuleSet | None, prior: PriorStepInputs,
                  investor: str | None = None) -> Terms:
    """Terms for one option. `rule_sets` may be an index (use `investor`) or a single RuleSet."""
    if isinstance(rule_sets, RuleSet):
        rs = rule_sets
        facts = build_facts(case_snapshot, prior)
    else:
        inv = investor or case_snapshot.case.investor
        flags, rs, facts, early = _prepare(case_snapshot, inv, prior, rule_sets)
        if rs is None or facts is None:
            return Terms(status="CANNOT_DECIDE", option=option, missing=early.missing if early else [],
                         cannot_decide_reason=early.cannot_decide_reason if early else "NO_RULES")
    if option not in rs.options:
        return Terms(status="CANNOT_DECIDE", option=option, rule_set=_ref(rs), cannot_decide_reason="UNKNOWN_OPTION",
                     missing=[Missing(fact="option", reason=f"{option} is not defined for {rs.investor}")])
    if not rs.options[option].in_scope:
        return Terms(status="CANNOT_DECIDE", option=option, rule_set=_ref(rs), cannot_decide_reason="OUT_OF_SCOPE",
                     missing=[Missing(fact="option", reason=f"{option} is a disposition option (out of scope)")])
    res, miss, reason = run_method(rs, option, facts)
    if res is None:
        names = miss or ["(see reason)"]
        return Terms(status="CANNOT_DECIDE", option=option, rule_set=_ref(rs), cannot_decide_reason="MISSING_INPUT",
                     missing=[Missing(fact=n, reason=reason) for n in names])
    opt = rs.options[option]
    rule_id = opt.rules[0] if opt.rules else None
    unverified = rs.verification.status != "CONFIRMED" or any(
        rs.rule(r).verification.status != "CONFIRMED" for r in opt.rules)
    figures = [Figure(name=o.name, value=o.value, unit=o.unit, rule_id=rule_id, method=opt.calc.method,
                      inputs_used=o.inputs, formula_ref=o.formula, rule_set=_ref(rs), unverified=unverified)
               for o in res.outputs]
    sched = [ScheduleLine(**s) for s in res.schedule]
    return Terms(option=option, figures=figures, schedule=sched, rule_set=_ref(rs), unverified=unverified)
