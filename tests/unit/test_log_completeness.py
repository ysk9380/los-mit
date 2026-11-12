"""After a full run the log holds everything the spec lists (FR-028): steps, tool calls with inputs and results, rule
versions, citations, flags, refusals and reviewer actions. Compared against the stored draft and decisions."""
import pytest

from loss_mit.workflow.models import DecisionIn, WorkflowError


def test_log_holds_every_required_record(wf, clean_case_id):
    cid = clean_case_id
    wf.submit(cid)
    with pytest.raises(WorkflowError):
        wf.decide(cid, DecisionIn(reviewer="", decision="ACCEPT", reason="x"))
    wf.decide(cid, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))
    L = wf.log.entries(cid)
    kinds = {e["kind"] for e in L}
    assert {"NODE_START", "NODE_END", "TOOL_CALL", "RULE_REF", "CITATION", "REFUSAL", "REVIEWER_ACTION", "INTERRUPT",
            "RESUME", "INPUT", "STATE"} <= kinds
    # every node that ran has start and end entries
    for n in ("intake", "documents", "hardship_income", "options", "review", "finalize"):
        assert any(e["kind"] == "NODE_START" and e["node"] == n for e in L), n
        assert any(e["kind"] == "NODE_END" and e["node"] == n for e in L), n
    # every tool call has an input and a result
    for e in (x for x in L if x["kind"] == "TOOL_CALL"):
        assert e["input"] is not None and e["output"] is not None, e["name"]
    # every rule id and rule-set version and every citation in the stored draft is in the log
    draft = wf.get(cid)["draft"]
    logged_refs = [r for e in L if e["kind"] == "RULE_REF" for r in (e["rule_refs"] or [])]
    for r in draft["rule_refs"]:
        assert r in logged_refs
    logged_cites = [c for e in L if e["kind"] == "CITATION" for c in (e["citations"] or [])]
    for c in draft["citations"]:
        assert c in logged_cites
    # the reviewer action and the refusal are logged with names and reasons
    ra = [e for e in L if e["kind"] == "REVIEWER_ACTION"]
    assert len(ra) == 1 and ra[0]["input"]["reviewer"] == "Dana" and ra[0]["input"]["reason"] == "ok"
    assert ra[0]["output"]["authenticated"] is False
    assert any(e["kind"] == "REFUSAL" and e["output"]["code"] == "REVIEWER_REQUIRED" for e in L)
    assert wf.log.verify() is None
