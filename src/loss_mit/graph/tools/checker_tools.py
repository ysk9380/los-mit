"""Independent checker tools (spec 003 FR-021, FR-022). The checker is given the case record only: inputs, cited
facts, findings, rule results and the draft. It is never given another step's reasoning, notes or explanations.
Its first part recomputes everything by calling the rules engine again; a model only judges letter-versus-record."""
from __future__ import annotations

from loss_mit.audit.wrap import audited

# keys of the record the checker may see; asserted in tests. No key holds reasoning text.
RECORD_KEYS = ("case", "assessment_values", "facts", "findings", "draft", "letters", "plan_choices")
BANNED_WORDS = ("reasoning", "rationale", "explanation", "notes", "thought", "support", "basis")


def build_record(store, case_id: str, run_no: int, version: int) -> dict:
    snap = store.get_kv(case_id, run_no, "snapshot")
    a = store.assessment(case_id, run_no) or {}
    d = store.draft(case_id, version)
    run = store.get_run(case_id)
    return {
        "case": snap,
        "assessment_values": {k: a.get(k) for k in ("hardship_class", "hardship_status", "evaluation_income")},
        "facts": [{k: f[k] for k in ("document_type", "field", "value", "page_citation")}
                  for f in store.facts(case_id, run_no) if f["legible"]],
        "findings": [{k: f[k] for k in ("kind", "document_type", "page_citation")} for f in store.findings(case_id, run_no)],
        "draft": {"outcome": d["outcome"], "recommended_option": d["recommended_option"], "terms": d["terms"],
                  "citations": d["citations"], "rule_refs": d["rule_refs"], "investor": d["payload"].get("investor"),
                  "evaluation_date": d["payload"].get("evaluation_date")},
        "letters": [{"letter_type": x["letter_type"], "body": x["body"], "figures": x["figures_json"]}
                    for x in store.letters(case_id, version)],
        "plan_choices": run["plan_choices"],
    }


def manifest_of(record: dict) -> dict:
    return {"keys": sorted(record), "draft_keys": sorted(record["draft"]),
            "finding_keys": sorted(record["findings"][0]) if record["findings"] else []}


@audited("recompute_draft")
def recompute_draft(record: dict) -> dict:
    """Run eligibility and terms again from the record alone, with the same engine."""
    from loss_mit.graph.tools.rules_tools import prior_inputs
    from loss_mit.graph.tools.rules_tools import compute_terms_tool, evaluate_eligibility_tool
    snap, d = record["case"], record["draft"]
    kinds = {}
    for f in record["findings"]:
        kinds.setdefault(f["kind"], []).append(f["document_type"])
    summary = {"missing": kinds.get("MISSING", []), "stale": kinds.get("STALE", []), "illegible": kinds.get("ILLEGIBLE", [])}
    prior = prior_inputs(record["assessment_values"], summary)
    ev = d["evaluation_date"]
    if snap["application"].get("borrower_intent") not in (None, "RETAIN"):
        return {"outcome": "OUT_OF_SCOPE", "recommended_option": None, "terms": []}
    elig = evaluate_eligibility_tool(snap, d["investor"], prior, ev, record["plan_choices"])
    outcome = elig["status"]
    if outcome == "CANNOT_DECIDE" and elig.get("cannot_decide_reason") == "OUT_OF_SCOPE":
        outcome = "OUT_OF_SCOPE"
    terms = []
    if outcome == "RECOMMENDED" and elig.get("recommended_option"):
        t = compute_terms_tool(snap, elig["recommended_option"], d["investor"], prior, ev, record["plan_choices"])
        terms = [{"name": f["name"], "value": f["value"], "rule_id": f.get("rule_id") or f"{t['option']}/{f.get('method')}",
                  "rule_set_version": f["rule_set"]["version"]} for f in t.get("figures", [])]
    return {"outcome": outcome, "recommended_option": elig.get("recommended_option"), "terms": terms}


@audited("verify_citations")
def verify_citations(record: dict) -> list[dict]:
    """Every cited document page must exist among the record's cited facts."""
    have = {(f["document_type"], f["page_citation"]) for f in record["facts"]}
    return [c for c in record["draft"]["citations"] if (c["document_type"], c["page"]) not in have
            and not any(dt == c["document_type"] for dt, _ in have)]
