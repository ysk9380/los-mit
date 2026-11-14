"""Claim checks (spec 006, research R6). An agent's answer is accepted only if its own tool results support every claim, and
a "nothing found" answer is accepted only if the tool that would have found something was called.

The checks raise UnsupportedClaim with one plain sentence. The loop gives the agent one chance to correct the answer; a
second rejection stops the run. Nothing here changes a result: findings, the assessment and the draft are built from the
ledger (the full tool results), never from the agent's words."""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from .loop import UnsupportedClaim

DOCUMENT_REQUIRED = ("check_completeness", "check_staleness", "check_legibility", "find_conflicts", "scan_instructions")
_NUM = re.compile(r"\d+(?:\.\d+)?")


def results(ledger: list[dict], tool: str) -> list[dict]:
    return [e["result"] for e in ledger if e["tool"] == tool and isinstance(e["result"], dict)]


def last(ledger: list[dict], tool: str) -> Optional[dict]:
    r = results(ledger, tool)
    return r[-1] if r else None


def require_tools(ledger: list[dict], tools: list[str] | tuple[str, ...]) -> None:
    called = {e["tool"] for e in ledger if "error" not in (e["result"] or {})}
    never = [t for t in tools if t not in called]
    if never:
        raise UnsupportedClaim(f"{never[0]} was not called (or returned an error), so the answer cannot be checked")


def _items(res: Optional[dict], key: str) -> set[str]:
    return {x[key] for x in (res or {}).get("items", []) if isinstance(x, dict) and key in x}


def _same(label: str, claimed: list[str], found: set[str]) -> None:
    claimed = set(claimed)
    extra, left_out = sorted(claimed - found), sorted(found - claimed)
    if extra:
        raise UnsupportedClaim(f"{label}: {extra[0]} is not in the tool result")
    if left_out:
        raise UnsupportedClaim(f"{label}: the tool result has {left_out[0]} but the answer does not")


def check_document_answer(answer, ledger: list[dict], required: tuple[str, ...] = DOCUMENT_REQUIRED) -> list[dict]:
    """Every list in the answer must equal what the matching tool returned. Returns the accepted claims."""
    a = answer.model_dump() if hasattr(answer, "model_dump") else dict(answer)
    require_tools(ledger, required)
    comp, stale, ill = last(ledger, "check_completeness"), last(ledger, "check_staleness"), last(ledger, "check_legibility")
    conf, scan = last(ledger, "find_conflicts"), last(ledger, "scan_instructions")
    _same("missing", a["missing"], set((comp or {}).get("missing", [])))
    _same("stale", a["stale"], _items(stale, "document_type"))
    _same("illegible", a["illegible"], _items(ill, "document_type"))
    _same("conflicts", a["conflicts"], _items(conf, "fact"))
    _same("instruction_text_documents", a["instruction_text_documents"], _items(scan, "document_type"))
    return [{"category": cat, "item": i} for cat in ("missing", "stale", "illegible", "conflicts", "instruction_text_documents")
            for i in sorted(a[cat])]


def check_hardship_answer(answer, ledger: list[dict], codes: dict[str, str], required: tuple[str, ...] = ("map_hardship_code", "reconcile_income")) -> dict:
    a = answer.model_dump() if hasattr(answer, "model_dump") else dict(answer)
    require_tools(ledger, required)
    mapped, inc = last(ledger, "map_hardship_code"), last(ledger, "reconcile_income")
    if mapped.get("hardship_class") is not None:
        if a["hardship_class"] != mapped["hardship_class"]:
            raise UnsupportedClaim(f"hardship_class: the tool says {mapped['hardship_class']}, the answer says {a['hardship_class']}")
        if a["hardship_status"] != (mapped.get("hardship_status") or "UNKNOWN"):
            raise UnsupportedClaim(f"hardship_status: the tool says {mapped.get('hardship_status') or 'UNKNOWN'}, the answer says {a['hardship_status']}")
        basis = "CODED"
    else:
        # no coded reason: the class may come from the letter, which the agent must have read; the status is set by code from the duration
        if not results(ledger, "read_hardship_letter"):
            raise UnsupportedClaim("hardship_class: no coded reason, and read_hardship_letter was not called")
        if a["hardship_class"] not in ("TEMPORARY", "PERMANENT", "DISASTER", "UNKNOWN"):
            raise UnsupportedClaim(f"hardship_class: {a['hardship_class']} cannot be taken from letter text")
        basis = "MODEL"
    if a["evaluation_income_source"] != inc.get("income_basis"):
        raise UnsupportedClaim(f"evaluation_income_source: the tool says {inc.get('income_basis')}, the answer says {a['evaluation_income_source']}")
    kept = [c for c in a["observations"] if c in codes]
    dropped = [str(c)[:40] for c in a["observations"] if c not in codes]
    return {"basis": basis, "observations": list(dict.fromkeys(kept)), "dropped": dropped}


def _numbers(text: str) -> set[Decimal]:
    out = set()
    for tok in _NUM.findall(text):
        try:
            out.add(Decimal(tok))
        except InvalidOperation:
            pass
    return out


def engine_numbers(ledger: list[dict]) -> set[Decimal]:
    text = "".join(json.dumps(e["result"], default=str) for e in ledger if e["tool"] in ("evaluate_eligibility", "compute_terms"))
    return _numbers(text)


def check_options_answer(answer, ledger: list[dict]) -> list[dict]:
    """Returns the accepted explanations. Each must name an option the engine evaluated, with its outcome, rule ids the engine
    returned for that option, and only numbers the engine returned."""
    a = answer.model_dump() if hasattr(answer, "model_dump") else dict(answer)
    require_tools(ledger, ("evaluate_eligibility",))
    elig = last(ledger, "evaluate_eligibility")
    rec = elig.get("recommended_option")
    if rec and not any(e["tool"] == "compute_terms" and (e["args"] or {}).get("option") == rec and "error" not in (e["result"] or {})
                       for e in ledger):
        raise UnsupportedClaim(f"compute_terms was not called for the recommended option {rec}")
    by_opt = {o["option"]: o for o in elig.get("options", [])}
    allowed_numbers = engine_numbers(ledger)
    known_tokens = sorted(set(by_opt) | {r["rule_id"] for o in by_opt.values() for r in o["rules"]}, key=len, reverse=True)
    accepted = []
    for e in a["explanations"]:
        o = by_opt.get(e["option"])
        if o is None:
            raise UnsupportedClaim(f"option: {e['option']} is not in the engine result")
        if e["outcome"] != o["outcome"]:
            raise UnsupportedClaim(f"outcome: the engine says {o['outcome']} for {e['option']}, the answer says {e['outcome']}")
        ids = {r["rule_id"] for r in o["rules"]}
        bad = [r for r in e["rule_ids"] if r not in ids]
        if bad:
            raise UnsupportedClaim(f"rule: {bad[0]} is not a rule of {e['option']} in the engine result")
        text = e["summary"]
        for token in known_tokens:
            text = text.replace(token, " ")           # digits inside option names and rule ids are not figures
        for n in _numbers(text):
            if n not in allowed_numbers:
                raise UnsupportedClaim(f"number: {n} is not in the engine result")
        accepted.append({"option": e["option"], "outcome": o["outcome"], "rule_ids": list(e["rule_ids"]), "source": "AGENT",
                         "summary": e["summary"][:300]})
    return accepted
