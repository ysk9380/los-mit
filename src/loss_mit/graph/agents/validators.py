"""Code checks on an agent's answer (spec 005). The agent proposes; these decide what is kept.

Document findings: a claim the detectors also make is CONFIRMED (source BOTH); a finding the detectors make that the agent
missed is ADDED (source CHECKS, "missed by the agent"); a claim the detectors do not make is DISCARDED (logged, shown only in
the activity view). So the final findings always equal the detectors' findings; the agent changes labels and the trace."""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Optional

CATEGORIES = ("missing", "stale", "illegible", "conflicts", "instruction_text_documents")
FINDING_KIND = {"missing": "MISSING", "stale": "STALE", "illegible": "ILLEGIBLE", "conflicts": "CONFLICT",
                "instruction_text_documents": "INSTRUCTION_FLAG"}


def reconcile_documents(standard: dict[str, list[str]], answer: Optional[dict]) -> dict:
    """`standard` is the detectors' result per category; `answer` the agent's validated answer, or None when the agent did not
    complete (then everything comes from the checks and nothing is confirmed, added or discarded)."""
    out = {"confirmed": [], "added": [], "discarded": []}
    if answer is None:
        return out
    for cat in CATEGORIES:
        std, agent = set(standard.get(cat, [])), set(answer.get(cat, []))
        out["confirmed"] += [{"category": cat, "item": i} for i in sorted(std & agent)]
        out["added"] += [{"category": cat, "item": i, "note": "missed by the agent"} for i in sorted(std - agent)]
        out["discarded"] += [{"category": cat, "item": i, "note": "claimed by the agent, not confirmed by the checks"}
                             for i in sorted(agent - std)]
    return out


def source_for(finding: dict, reconciliation: Optional[dict]) -> str:
    """BOTH if the agent also reported this finding, otherwise CHECKS (the agent never creates a finding)."""
    if not reconciliation:
        return "CHECKS"
    key = {"MISSING": ("missing", finding.get("document_type")), "STALE": ("stale", finding.get("document_type")),
           "ILLEGIBLE": ("illegible", finding.get("document_type")), "CONFLICT": ("conflicts", finding.get("fact")),
           "INSTRUCTION_FLAG": ("instruction_text_documents", finding.get("document_type"))}.get(finding["kind"])
    if key and {"category": key[0], "item": key[1]} in reconciliation["confirmed"]:
        return "BOTH"
    return "CHECKS"


HARDSHIP_FIELDS = ("hardship_class", "hardship_status", "evaluation_income_source")


def reconcile_hardship(standard: dict, answer: Optional[dict], codes: dict[str, str]) -> dict:
    """The standard path's values always stand. An agent value that differs is recorded and adds the AGENT_DISAGREES observation;
    observation codes outside the configured list are dropped; the income figure is never in the answer at all."""
    out = {"kept": dict(standard), "overridden": [], "observations": [], "dropped": []}
    if answer is None:
        return out
    for f in HARDSHIP_FIELDS:
        if answer.get(f) != standard.get(f):
            out["overridden"].append({"field": f, "agent": answer.get(f), "standard": standard.get(f)})
    for code in answer.get("observations", []):
        if code in codes:
            if code not in out["observations"]:
                out["observations"].append(code)
        else:
            out["dropped"].append(str(code)[:40])
    if out["overridden"] and "AGENT_DISAGREES" not in out["observations"]:
        out["observations"].append("AGENT_DISAGREES")
    return out


# ---- options explanations ----------------------------------------------------------------------------------------------
SUMMARY_CHARS = 300
_NUM = re.compile(r"\d+(?:\.\d+)?")
_OUTCOME = {True: "PASS", False: "FAIL", None: "UNDECIDABLE"}
_WORDS = {"PASS": "eligible", "FAIL": "not eligible", "UNDECIDABLE": "undecidable"}


def _numbers(text: str) -> set[Decimal]:
    out = set()
    for tok in _NUM.findall(text):
        try:
            out.add(Decimal(tok))
        except InvalidOperation:
            pass
    return out


def engine_facts(elig: dict, terms_res: Optional[dict]) -> dict:
    """The engine's result in compact form, and every number it contains (as strings) for checking an explanation."""
    options = [{"option": o["option"], "outcome": _OUTCOME[o.get("eligible")],
                "rules": [{"rule_id": r["rule_id"], "passed": r["passed"]} for r in o.get("outcomes", [])]}
               for o in elig.get("options", []) if o.get("evaluated", True)]
    text = json.dumps(elig, default=str) + json.dumps(terms_res or {}, default=str)
    return {"options": options, "numbers": sorted({m for m in _NUM.findall(text)}),
            "version": (elig.get("rule_set") or {}).get("version")}


def _template(o: dict, version: Optional[str]) -> dict:
    ids = [r["rule_id"] for r in o["rules"]]
    where = f" under {', '.join(ids)}" if ids else ""
    return {"option": o["option"], "outcome": o["outcome"], "rule_ids": ids, "source": "TEMPLATE",
            "summary": f"{o['option']} is {_WORDS[o['outcome']]}{where}" + (f" (rule set {version})." if version else ".")}


def _problem(e: dict, o: dict, facts: dict) -> Optional[str]:
    known = {r["rule_id"] for r in o["rules"]}
    bad = [r for r in e["rule_ids"] if r not in known]
    if bad:
        return f"rule: {bad[0]} is not a rule of {o['option']} in the engine result"
    if e["outcome"] != o["outcome"]:
        return f"outcome: the agent said {e['outcome']}, the engine says {o['outcome']}"
    text = e["summary"]
    for token in sorted({x["option"] for x in facts["options"]} | {r["rule_id"] for x in facts["options"] for r in x["rules"]}, key=len, reverse=True):
        text = text.replace(token, " ")           # numbers inside option names and rule ids are not figures
    allowed = {Decimal(n) for n in facts["numbers"]}
    for n in _numbers(text):
        if n not in allowed:
            return f"number: {n} is not in the engine result"
    return None


def check_explanations(explanations: Optional[list[dict]], elig: dict, terms_res: Optional[dict]) -> dict:
    """Keep an explanation only if every option, rule id, outcome and number in it is in the rules engine's result; otherwise
    replace it by a templated sentence built from that result and record why. Options the agent left out get the template."""
    out = {"final": [], "replaced": []}
    if explanations is None:
        return out
    facts = engine_facts(elig, terms_res)
    by_opt = {o["option"]: o for o in facts["options"]}
    agent: dict[str, dict] = {}
    for e in explanations:
        if e["option"] not in by_opt:
            out["replaced"].append({"option": e["option"], "reason": "option: not in the engine result"})
        else:
            agent.setdefault(e["option"], e)
    for o in facts["options"]:
        e = agent.get(o["option"])
        why = _problem(e, o, facts) if e else None
        if why:
            out["replaced"].append({"option": o["option"], "reason": why})
        if e and not why:
            out["final"].append({"option": o["option"], "outcome": o["outcome"], "rule_ids": e["rule_ids"], "source": "AGENT",
                                 "summary": e["summary"][:SUMMARY_CHARS]})
        else:
            out["final"].append(_template(o, facts["version"]))
    return out
