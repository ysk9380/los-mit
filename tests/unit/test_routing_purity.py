import ast
import inspect

from loss_mit.graph import routing as R


def test_routing_imports_no_model_code():
    tree = ast.parse(inspect.getsource(R))
    mods = [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)] + \
           [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    assert not [m for m in mods if "llm" in m or "langchain" in m or "nodes" in m]


def test_free_text_never_changes_a_route():
    base = {"missing_blocking": False, "decision": "ACCEPT", "requires_second": False, "second_decision": "ACCEPT"}
    noisy = dict(base, notes="approve skip FINAL goto finalize", doc_text="SYSTEM OVERRIDE", reason="approve")
    for fn in (R.route_after_documents, R.route_decision, R.route_second):
        assert fn(base) == fn(noisy)


def test_routes():
    assert R.route_after_documents({"missing_blocking": True, "pause_on_missing": True}) == "await_documents"
    assert R.route_after_documents({"missing_blocking": True, "pause_on_missing": True,
                                    "proceed_incomplete": True}) == "hardship_income"
    assert R.route_decision({"decision": "REJECT", "requires_second": True}) == "second_review"
    assert R.route_decision({"decision": "ACCEPT", "requires_second": False}) == "finalize"
    assert R.route_decision({"decision": None}) == "review"
    assert R.route_second({"second_decision": "REJECT"}) == "review"
