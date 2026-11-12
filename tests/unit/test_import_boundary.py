"""Spec 003: graph, workflow, api, audit never touch the answer key; nothing can send a letter."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "loss_mit"
PKGS = ["graph", "workflow", "api", "audit"]
FORBIDDEN = ("loss_mit.evaluation", "AnswerKeyRepository", "answer_key")


def _files():
    for p in PKGS:
        yield from (SRC / p).rglob("*.py")


def test_no_answer_key_imports():
    bad = []
    for f in _files():
        tree = ast.parse(f.read_text())
        for n in ast.walk(tree):
            names = []
            if isinstance(n, ast.Import):
                names = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                names = [n.module or ""] + [a.name for a in n.names]
            for nm in names:
                if any(x in nm for x in FORBIDDEN):
                    bad.append((str(f), nm))
    assert not bad, bad


def test_no_send_function():
    bad = []
    for f in _files():
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.lower().startswith("send"):
                bad.append((str(f), n.name))
    assert not bad, bad
