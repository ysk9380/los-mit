"""The shared record builder (spec 006 T004): the API record and the tool server's record are the same thing."""
from loss_mit.workflow.record import build_record, thread_id
from loss_mit.workflow.store import WorkflowStore


def test_a_stored_case_builds_a_record_and_an_unknown_case_none(tmp_path):
    store = WorkflowStore(tmp_path / "w.db")
    store.create_run("LM-1", None)
    rec = build_record(store, "LM-1")
    assert rec["case_id"] == "LM-1" and rec["status"] == "RUNNING" and rec["draft"] is None and rec["stopped"] is None
    assert build_record(store, "LM-2") is None


def test_a_stopped_run_shows_its_reason(tmp_path):
    store = WorkflowStore(tmp_path / "w.db")
    store.create_run("LM-1", None)
    store.set_stopped("LM-1", "DOCUMENT", "STEP_LIMIT", "documents")
    rec = build_record(store, "LM-1")
    assert rec["status"] == "AGENT_STOPPED" and rec["stopped"]["reason"] == "STEP_LIMIT" and rec["stopped"]["agent"] == "DOCUMENT"


def test_thread_ids_match_the_graph():
    from loss_mit.graph.build import thread_id as graph_thread_id
    assert thread_id("LM-1", 1) == graph_thread_id("LM-1", 1) and thread_id("LM-1", 3) == graph_thread_id("LM-1", 3)
