"""Agents cannot reach the answer key or anything that decides (spec 005 T013). A scan of the code, so a violation fails for good."""
import ast
from pathlib import Path

AGENTS = Path(__file__).resolve().parents[2] / "src" / "loss_mit" / "graph" / "agents"
FORBIDDEN_CALLS = {"decide", "update_run", "save_letter", "record_decision", "set_draft_status", "save_draft", "upsert_document"}
FORBIDDEN_IMPORT = ("loss_mit.evaluation", "AnswerKeyRepository", "answer_key")


def trees():
    return [(f, ast.parse(f.read_text())) for f in sorted(AGENTS.glob("*.py"))]


def test_agents_never_import_the_answer_key():
    bad = []
    for f, t in trees():
        for n in ast.walk(t):
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                ([n.module or ""] + [a.name for a in n.names]) if isinstance(n, ast.ImportFrom) else []
            bad += [(f.name, x) for x in names if any(b in x for b in FORBIDDEN_IMPORT)]
    assert not bad, bad


def test_agent_code_never_calls_anything_that_decides_edits_or_finalizes():
    bad = []
    for f, t in trees():
        for n in ast.walk(t):
            if isinstance(n, ast.Attribute) and n.attr in FORBIDDEN_CALLS:
                bad.append((f.name, n.attr))
    assert not bad, bad


def test_the_package_is_not_empty():
    assert len(trees()) >= 8
