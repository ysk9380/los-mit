"""Every fact the engine can read, and every fact a rule file refers to, must be a servicing/submitted fact. None may be a
protected attribute or a stand-in for one."""
import json

from loss_mit.rules.expr import collect_refs
from loss_mit.rules import build_facts, load_rule_sets

from .factory import RULES
from .support import prior_for

PROTECTED_TOKENS = {"name", "address", "street", "city", "zip", "county", "tract", "census", "birth", "dob", "age",
                    "language", "cohort", "gender", "sex", "race", "ethnic", "religion", "national", "marital",
                    "familial", "disability", "fico", "ssn", "phone", "email", "score"}


def protected(name: str) -> bool:
    tokens = set(name.lower().replace(".", "_").split("_"))
    return bool(tokens & PROTECTED_TOKENS)


def test_fact_names_contain_no_protected_attribute(snap, answers):
    s = snap("LM-2026-00001")
    facts = build_facts(s, prior_for(answers, "LM-2026-00001", s))
    bad = [k for k in facts if protected(k)]
    assert bad == []


def test_rule_files_only_refer_to_known_non_protected_facts(snap, answers):
    s = snap("LM-2026-00001")
    known = set(build_facts(s, prior_for(answers, "LM-2026-00001", s)))
    idx = load_rule_sets(RULES, use_cache=False)
    for rs in idx.sets:
        refs = set()
        for r in rs.rules:
            refs |= collect_refs(r.when, "fact")
        for e in rs.derived_facts.values():
            refs |= collect_refs(e, "fact")
        derived = set(rs.derived_facts)
        unknown = {f for f in refs if f not in known and f not in derived and not f.startswith("calc.")}
        assert unknown == set(), (rs.investor, unknown)
        assert not [f for f in refs if protected(f)]
