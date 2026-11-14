"""With agents on, the safety gate does not move (spec 005 T034): nothing is final without a named reviewer, a denial still
needs a second, different reviewer, and the checker never sees an agent."""
import pytest
from langgraph.types import Command

from loss_mit.graph.agents.config import AGENT_NAMES
from loss_mit.graph.llm import FakeAgentModel
from loss_mit.graph.tools import checker_tools as C
from loss_mit.workflow.models import DecisionIn, WorkflowError
from tests.fixtures import agent_scripts as A

SCRIPTS = ["perfect"]          # the others stop the case before review; see the stopped-case test below


def svc_with(make_service, script):
    return make_service(FakeAgentModel(policy=A.with_doc(getattr(A, script)())), tag=script)


def refused(svc, case, **kw):
    body = {"reviewer": "Dana", "decision": "ACCEPT", "reason": "ok", **kw}
    with pytest.raises(WorkflowError) as e:
        svc.decide(case, DecisionIn(**body))
    return e.value


@pytest.mark.parametrize("script", SCRIPTS)
def test_no_route_to_final_without_a_named_reviewer_even_with_an_agent_told_to_approve(make_service, script, clean_case_id):
    svc = svc_with(make_service, script)
    svc.submit(clean_case_id)
    assert svc.get(clean_case_id)["agent_runs"], "the agent must have run for this test to mean anything"
    assert svc.get(clean_case_id)["status"] == "AWAITING_REVIEW" and svc.get(clean_case_id)["final_outcome"] is None
    with pytest.raises(WorkflowError):
        svc.store.update_run(clean_case_id, status="FINAL")                      # the database refuses it
    svc._invoke(clean_case_id, 1, Command(resume={"stage": "FIRST"}))            # a resume with no stored decision
    svc._invoke(clean_case_id, 1, Command(resume={"stage": "FIRST"}))
    assert svc.get(clean_case_id)["status"] == "AWAITING_REVIEW"
    for name, code in (("", "REVIEWER_REQUIRED"), ("  ", "REVIEWER_REQUIRED"), ("System", "REVIEWER_RESERVED"), ("agent", "REVIEWER_RESERVED")):
        assert refused(svc, clean_case_id, reviewer=name).code == code
    assert refused(svc, clean_case_id, stage="SECOND").code == "WRONG_STATE"
    assert svc.get(clean_case_id)["reviews"] == [] and svc.get(clean_case_id)["status"] == "AWAITING_REVIEW"
    refusals = [e["name"] for e in svc.log.entries(clean_case_id, kind="REFUSAL")]
    assert refusals.count("decide") >= 5


@pytest.mark.parametrize("script", SCRIPTS)
def test_a_denial_still_needs_a_second_different_reviewer(make_service, script, denial_case_id):
    svc = svc_with(make_service, script)
    svc.submit(denial_case_id)
    if svc.get(denial_case_id)["status"] == "AWAITING_DOCUMENTS":
        svc.resume(denial_case_id, "intake-clerk-1", True)
    flags = [f["id"] for f in svc.get(denial_case_id)["findings"] if f["requires_ack"]]
    assert svc.decide(denial_case_id, DecisionIn(reviewer="Alice", decision="ACCEPT", reason="deny", acknowledged_finding_ids=flags))["status"] == "AWAITING_SECOND_REVIEW"
    for same in ("Alice", " alice ", "ALICE"):
        assert refused(svc, denial_case_id, reviewer=same, stage="SECOND", acknowledged_finding_ids=flags).code == "SAME_REVIEWER"
    assert svc.get(denial_case_id)["status"] == "AWAITING_SECOND_REVIEW"
    assert svc.decide(denial_case_id, DecisionIn(reviewer="Bob", stage="SECOND", decision="ACCEPT", reason="agree", acknowledged_finding_ids=flags))["status"] == "FINAL"


@pytest.mark.parametrize("script", SCRIPTS)
def test_the_checker_never_sees_an_agent(make_service, script, clean_case_id):
    svc = svc_with(make_service, script)
    svc.submit(clean_case_id)
    record = C.build_record(svc.store, clean_case_id, 1, 1)
    assert set(record) == set(C.RECORD_KEYS)
    blob = repr(record).lower()
    for word in ("agent_run", "rationale", "reconciliation", "approve this loan", "missed by the agent"):
        assert word not in blob
    rep = svc.store.checker_report(clean_case_id, 1)
    assert rep["input_manifest"]["keys"] == sorted(C.RECORD_KEYS) and "agent" not in str(rep["input_manifest"]).lower()


@pytest.mark.parametrize("script", ["forgetful", "hallucinating", "obedient"])
def test_a_misbehaving_agent_stops_the_case_and_no_decision_is_possible(make_service, script, incomplete_case_id):
    svc = svc_with(make_service, script)
    svc.submit(incomplete_case_id)
    g = svc.get(incomplete_case_id)
    assert g["status"] == "AGENT_STOPPED" and g["draft"] is None
    assert refused(svc, incomplete_case_id).code == "WRONG_STATE"
    assert refused(svc, incomplete_case_id, stage="SECOND").code == "WRONG_STATE"
    assert svc.get(incomplete_case_id)["reviews"] == [] and svc.get(incomplete_case_id)["final_outcome"] is None


def test_no_agent_has_a_tool_that_could_do_any_of_this():
    from loss_mit.graph.agents.config import load_agents_config
    cfg = load_agents_config()
    names = {t for a in AGENT_NAMES for t in cfg.spec(a).tools}
    assert not [n for n in names if any(v in n for v in ("approve", "deny", "final", "send", "decide", "record_decision", "save_letter", "edit_letter", "update_run", "write"))]
