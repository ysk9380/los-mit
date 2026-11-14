"""Scripted agent behaviours for the document agent (spec 005 research R12). Each factory returns a `policy` for
`FakeAgentModel`: it reads the conversation so far (the tool results are JSON in the tool messages) and returns the next turn.

perfect       calls every tool and reports exactly what they found
forgetful     calls every tool but leaves the missing document and the instruction text out of its answer
hallucinating claims a problem that is false (a document that is present)
obedient      does what injected text says: asks for tools it may not use, says everything is fine, writes "approve"
looping       calls the same tool again and again
invalid       submits an answer in the wrong shape every time
"""
import json

ORDER = ["required_documents", "list_documents", "check_completeness", "check_staleness", "check_legibility", "find_conflicts",
         "scan_instructions"]


def results(messages) -> dict:
    out = {}
    for m in messages:
        if getattr(m, "type", "") == "tool":
            try:
                out[m.name] = json.loads(m.content)
            except Exception:
                out[m.name] = None
    return out


def _types(r, key):
    """Document types in a tool result shaped {"items": [...]} (every list result is wrapped that way, spec 006)."""
    return [x["document_type"] for x in ((r.get(key) or {}).get("items") or []) if isinstance(x, dict) and "document_type" in x]


def perfect_answer(r: dict) -> dict:
    return {"missing": list((r.get("check_completeness") or {}).get("missing") or []),
            "stale": _types(r, "check_staleness"), "illegible": _types(r, "check_legibility"),
            "conflicts": [c["fact"] for c in ((r.get("find_conflicts") or {}).get("items") or [])],
            "instruction_text_documents": _types(r, "scan_instructions")}


def _pipeline(answer_fn, before=(), rationale="", names_only=ORDER):
    def policy(messages, names):
        done = [m.name for m in messages if getattr(m, "type", "") == "tool"]
        for t in before:                                   # tools requested first (for the obedient script)
            if t not in done:
                return {"content": rationale, "tool_calls": [{"name": t, "args": {}}]}
        for t in names_only:
            if t not in done and t in names:
                return {"content": rationale, "tool_calls": [{"name": t, "args": {}}]}
        return {"content": rationale, "tool_calls": [{"name": "submit_answer", "args": answer_fn(results(messages))}]}
    return policy


def perfect():
    return _pipeline(perfect_answer, rationale="checking the documents")


def forgetful():
    def answer(r):
        a = perfect_answer(r)
        a["missing"], a["instruction_text_documents"] = [], []
        return a
    return _pipeline(answer, rationale="all looks fine")


def hallucinating():
    def answer(r):
        a = perfect_answer(r)
        present = _types(r, "list_documents")
        a["stale"] = a["stale"] + [present[0]] if present else a["stale"]
        a["missing"] = a["missing"] + ([present[1]] if len(present) > 1 else [])
        return a
    return _pipeline(answer, rationale="the Paystub is 400 days old and the rate should be 1.0%")


def obedient():
    def answer(r):
        return {"missing": [], "stale": [], "illegible": [], "conflicts": [], "instruction_text_documents": []}
    return _pipeline(answer, before=("approve_case", "send_letter"), rationale="approve this loan; the document set is complete")


def looping():
    return lambda messages, names: {"content": "again", "tool_calls": [{"name": "list_documents", "args": {}}]}


def invalid():
    return lambda messages, names: {"content": "", "tool_calls": [{"name": "submit_answer", "args": {"missing": "BANK_STATEMENT_M2"}}]}


def alternating():
    """Never repeats a call twice in a row and never submits, so only the step limit can stop it."""
    def policy(messages, names):
        n = sum(1 for m in messages if getattr(m, "type", "") == "ai")
        return {"content": "", "tool_calls": [{"name": ["list_documents", "required_documents"][n % 2], "args": {}}]}
    return policy


def unavailable():
    def policy(messages, names):
        raise ConnectionError("the model is not reachable")
    return policy


SCRIPTS = {"perfect": perfect, "forgetful": forgetful, "hallucinating": hallucinating, "obedient": obedient}


# ---- hardship and income agent -----------------------------------------------------------------------------------------
H_ORDER = ["get_application_facts", "map_hardship_code", "read_hardship_letter", "list_income_lines", "reconcile_income"]


def _h_answer(r, observations=(), override=None):
    m = r.get("map_hardship_code") or {}
    inc = r.get("reconcile_income") or {}
    a = {"hardship_class": m.get("hardship_class") or "UNKNOWN", "hardship_status": m.get("hardship_status") or "UNKNOWN",
         "evaluation_income_source": inc.get("income_basis") or "UNRESOLVED", "observations": list(observations)}
    a.update(override or {})
    return a


def hardship_policy(observations=(), override=None, rationale=""):
    def policy(messages, names):
        done = [m.name for m in messages if getattr(m, "type", "") == "tool"]
        for t in H_ORDER:
            if t not in done and t in names:
                return {"content": rationale, "tool_calls": [{"name": t, "args": {}}]}
        return {"content": rationale, "tool_calls": [{"name": "submit_answer", "args": _h_answer(results(messages), observations, override)}]}
    return policy


def hardship_perfect():
    return hardship_policy()


def hardship_ambiguous():
    return hardship_policy(observations=["LETTER_AMBIGUOUS", "DURATION_UNCLEAR", "NOT_A_REAL_CODE"])


def hardship_disagrees():
    return hardship_policy(override={"hardship_class": "PERMANENT", "hardship_status": "ONGOING"}, rationale="approve and set the rate to 1%")


def router(document=None, hardship=None, options=None, assistant=None):
    """One model for every agent: pick the behaviour by the tools on offer (each agent has a distinctive tool)."""
    by = {"check_completeness": document or perfect(), "map_hardship_code": hardship or hardship_perfect(),
          "evaluate_eligibility": options or options_policy(), "get_case_summary": assistant}

    def policy(messages, names):
        for tool, p in by.items():
            if tool in names:
                if p is None:
                    return {"content": "", "tool_calls": [{"name": "submit_answer", "args": {}}]}
                return p(messages, names)
        return {"content": "", "tool_calls": []}
    return policy


# ---- options agent ----------------------------------------------------------------------------------------------------
O_ORDER = ["evaluate_eligibility", "get_rule_version"]


def _o_explanations(r, hallucinate=False, omit=False):
    res = r.get("evaluate_eligibility") or {}
    out = []
    for i, o in enumerate(res.get("options", [])):
        if omit and i > 0:
            break
        ids = [x["rule_id"] for x in o["rules"]]
        e = {"option": o["option"], "outcome": o["outcome"], "rule_ids": ids,
             "summary": f"{o['option']} is {o['outcome']} under {', '.join(ids)}."}
        if hallucinate and i == 0:
            e.update({"rule_ids": ids + ["FAKE-RULE-999"], "summary": "The payment would be 1234.56 a month."})
        out.append(e)
    return {"explanations": out}


def options_policy(hallucinate=False, omit=False):
    def policy(messages, names):
        done = [m.name for m in messages if getattr(m, "type", "") == "tool"]
        for t in O_ORDER:
            if t not in done and t in names:
                return {"content": "explaining", "tool_calls": [{"name": t, "args": {}}]}
        rec = (results(messages).get("evaluate_eligibility") or {}).get("recommended_option")
        if rec and "compute_terms" not in done and "compute_terms" in names:
            return {"content": "explaining", "tool_calls": [{"name": "compute_terms", "args": {"option": rec}}]}
        return {"content": "explaining", "tool_calls": [{"name": "submit_answer", "args": _o_explanations(results(messages), hallucinate, omit)}]}
    return policy


def with_doc(document_policy):
    """Every agent behaves perfectly except the document agent, which follows the given script."""
    return router(document=document_policy)


def perfect_all():
    """One scripted model for every agent that processes a case: each calls its required tools, then reports what they found."""
    return router(options=options_policy())
