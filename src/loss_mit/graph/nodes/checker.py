"""checker: an independent review of the case record. It never changes the draft (FR-022). Its verdict comes from
deterministic checks; a model's judgement of the letters is advisory and is shown to the reviewer beside it."""
from __future__ import annotations

from pydantic import BaseModel

from loss_mit.graph.llm import model_name_of, structured_call
from loss_mit.graph.tools import checker_tools as C


class LetterJudgement(BaseModel):
    consistent: bool
    issues: list[str]


def checker(state, env):
    case_id, run_no, v = state["case_id"], state["run_no"], state["draft_version"]
    record = C.build_record(env.store, case_id, run_no, v)
    checks = []

    again = C.recompute_draft(record)
    d = record["draft"]
    ok = again["outcome"] == d["outcome"] and again["recommended_option"] == d["recommended_option"]
    checks.append({"name": "eligibility_recompute", "result": "PASS" if ok else "FAIL", "advisory": False,
                   "detail": "outcome and option reproduced" if ok else
                   f"draft says {d['outcome']}/{d['recommended_option']}; recomputed {again['outcome']}/"
                   f"{again['recommended_option']}"})
    mine = {t["name"]: t for t in again["terms"]}
    bad = []
    for t in d["terms"]:
        r = mine.get(t["name"])
        if r is None or str(r["value"]) != str(t["value"]) or r["rule_id"] != t["rule_id"] or \
                r["rule_set_version"] != t["rule_set_version"]:
            bad.append(f"{t['name']}: draft {t['value']} ({t['rule_id']} {t['rule_set_version']}), recomputed "
                       f"{r['value'] if r else 'nothing'}")
    if not d["terms"] and again["terms"]:
        bad.append("the draft has no figures but the engine computes some")
    checks.append({"name": "terms_recompute", "result": "FAIL" if bad else "PASS", "advisory": False,
                   "detail": "; ".join(bad) if bad else f"{len(d['terms'])} figures reproduced"})
    unc = C.verify_citations(record)
    checks.append({"name": "citations_exist", "result": "FAIL" if unc else "PASS", "advisory": False,
                   "detail": f"citations not found among the record's facts: {unc}" if unc else "all citations found"})
    figs_bad = []
    by = {t["name"]: str(t["value"]) for t in d["terms"]}
    import json
    for L in record["letters"]:
        for n, val in json.loads(L["figures"] or "{}").items():
            if by.get(n) != str(val):
                figs_bad.append(f"{L['letter_type']}: {n}={val}")
    checks.append({"name": "letter_figures", "result": "FAIL" if figs_bad else "PASS", "advisory": False,
                   "detail": "; ".join(figs_bad) if figs_bad else "letter figures equal the draft's figures"})

    model_label = "deterministic only"
    if env.checker_model is not None and record["letters"]:
        model_label = model_name_of(env.checker_model)
        j = structured_call(env.checker_model, LetterJudgement,
                            "Does each letter text agree with the recorded outcome and figures? List any issue.",
                            {"outcome": d["outcome"], "option": d["recommended_option"],
                             "figures": by, "letters": [x["body"] for x in record["letters"]]}, "letter_consistency")
        if j is None:
            checks.append({"name": "letter_consistency", "result": "SKIPPED", "advisory": True,
                           "detail": "the checker model gave no valid answer"})
        else:
            checks.append({"name": "letter_consistency", "result": "PASS" if j.consistent else "FAIL", "advisory": True,
                           "detail": "; ".join(j.issues) if j.issues else ("consistent" if j.consistent else "no detail")})
    verdict = "DISPUTES" if any(c["result"] == "FAIL" and not c["advisory"] for c in checks) else "AGREES"
    rid = env.store.save_checker_report(case_id, v, model_label, verdict, checks, C.manifest_of(record))
    env.store.update_draft_payload(case_id, v, env.store.draft(case_id, v)["payload"], rid)
    findings = [{"kind": "CHECKER_DISPUTE", "severity": "WARN", "requires_ack": True,
                 "detail": f"checker: {c['name']}: {c['detail']}"} for c in checks if c["result"] == "FAIL"
                and not c["advisory"]]
    if findings:
        env.store.add_findings(case_id, run_no, findings)
    env.store.update_run(case_id, step="checker")
    return {}
