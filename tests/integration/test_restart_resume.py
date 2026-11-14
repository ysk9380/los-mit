"""A run stopped at the review interrupt resumes from its checkpoint after a restart (T034)."""
from loss_mit.audit.log import AuditLog
from loss_mit.graph import settings as S
from tests.fixtures.agents_env import make_env
from loss_mit.graph.service import CaseWorkflowService
from loss_mit.workflow.models import DecisionIn
from loss_mit.workflow.store import WorkflowStore


def new_service():
    env = make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()))
    return CaseWorkflowService(env, str(S.checkpoint_db_path()))


def test_resume_after_restart_continues_without_rerunning_completed_calls(wf, clean_case_id, tmp_path):
    wf.submit(clean_case_id)
    before = [e["seq"] for e in wf.log.entries(clean_case_id, kind="TOOL_CALL")]
    n_before = len(before)
    wf.close()
    again = new_service()  # fresh objects over the same files = a process restart
    try:
        assert again.get(clean_case_id)["status"] == "AWAITING_REVIEW"
        out = again.decide(clean_case_id, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))
        assert out["status"] == "FINAL"
        calls = again.log.entries(clean_case_id, kind="TOOL_CALL")
        assert [e["seq"] for e in calls[:n_before]] == before           # nothing already logged ran again
        assert {e["node"] for e in calls[n_before:]} <= {"review", "finalize"}   # only the closing steps added calls
        assert again.log.verify() is None
    finally:
        again.close()
