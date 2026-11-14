"""No MCP tool can write, approve, deny, finalize, send, or change a review, decision or letter (spec 006 FR-016)."""
import sqlite3

import pytest

from loss_mit.mcp_server.server import ToolContext, build_app
from loss_mit.workflow.store import WorkflowStore
from loss_mit.graph.agents.mcp_client import McpToolClient

DOCUMENTED = {"required_documents", "list_documents", "check_completeness", "check_staleness", "check_legibility", "find_conflicts",
              "scan_instructions", "get_application_facts", "map_hardship_code", "read_hardship_letter", "list_income_lines",
              "reconcile_income", "evaluate_eligibility", "compute_terms", "get_rule_version", "get_case_summary", "get_term",
              "get_rule_result", "get_document_fact", "list_findings", "get_deadlines", "get_review_history"}
FORBIDDEN = ("approve", "deny", "final", "send", "decide", "write", "update", "delete", "save", "record_decision", "set_", "edit")
READ_VERBS = ("get_", "list_", "check_", "find_", "scan_", "read_", "required_", "evaluate_", "compute_", "map_", "reconcile_")


def test_the_server_offers_exactly_the_documented_tools_and_none_can_write(tmp_path):
    store = WorkflowStore(tmp_path / "w.db")
    client = McpToolClient.in_memory(build_app(ToolContext.from_env(store=store)))
    names = set(client._listing())
    client.close()
    assert names == DOCUMENTED
    assert not [n for n in names if any(f in n for f in FORBIDDEN)]
    assert all(n.startswith(READ_VERBS) for n in names)             # every tool name is a read or a calculation


def test_the_servers_own_database_handle_is_read_only(tmp_path):
    WorkflowStore(tmp_path / "w.db").create_run("C1", None)
    ro = WorkflowStore(tmp_path / "w.db", readonly=True)
    assert ro.get_run("C1")["status"] == "RUNNING"
    with pytest.raises(sqlite3.OperationalError):
        ro._c.execute("update case_run set status='FINAL' where case_id='C1'")
    with pytest.raises(sqlite3.OperationalError):
        ro._c.execute("insert into kv values ('C1', 1, 'k', '{}')")
