import ast
from pathlib import Path

RULES_SRC = Path(__file__).resolve().parents[2] / "src" / "loss_mit" / "rules"


def test_rules_package_never_touches_the_answer_key():
    for p in RULES_SRC.rglob("*.py"):
        text = p.read_text()
        assert "answer_key" not in text.lower(), p
        tree = ast.parse(text)
        for n in ast.walk(tree):
            mods = []
            if isinstance(n, ast.ImportFrom):
                mods = [n.module or ""] + [a.name for a in n.names]
            elif isinstance(n, ast.Import):
                mods = [a.name for a in n.names]
            for m in mods:
                assert "evaluation" not in m, f"{p} imports {m}"
                assert "AnswerKeyRepository" not in m


def test_only_allowed_data_package_imports():
    allowed = {"loss_mit.data.reads"}
    for p in RULES_SRC.rglob("*.py"):
        for n in ast.walk(ast.parse(p.read_text())):
            if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("loss_mit.data"):
                assert n.module in allowed, f"{p} imports {n.module}"


def test_no_network_or_model_imports():
    banned = {"requests", "urllib", "http", "socket", "httpx", "langchain", "langchain_ollama", "ollama", "openai", "anthropic"}
    for p in RULES_SRC.rglob("*.py"):
        for n in ast.walk(ast.parse(p.read_text())):
            names = []
            if isinstance(n, ast.Import):
                names = [a.name.split(".")[0] for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module:
                names = [n.module.split(".")[0]]
            assert not (set(names) & banned), f"{p} imports {names}"
