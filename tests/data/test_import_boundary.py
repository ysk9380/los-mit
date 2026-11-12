import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "loss_mit"


def modules_outside_evaluation():
    for p in SRC.rglob("*.py"):
        if "evaluation" in p.relative_to(SRC).parts:
            continue
        yield p


def test_nothing_outside_evaluation_imports_answer_key_repository():
    offenders = []
    for p in modules_outside_evaluation():
        tree = ast.parse(p.read_text())
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and (n.module or "").endswith("answer_key_repository"):
                offenders.append(str(p))
            if isinstance(n, ast.ImportFrom) and (n.module or "").endswith("evaluation"):
                offenders.append(str(p))
            if isinstance(n, ast.Import) and any("evaluation" in a.name for a in n.names):
                offenders.append(str(p))
            if isinstance(n, ast.ImportFrom) and any(a.name == "AnswerKeyRepository" for a in n.names):
                offenders.append(str(p))
            if isinstance(n, ast.ImportFrom) and any(a.name == "evaluation" for a in n.names):
                offenders.append(str(p))
    assert offenders == []


# loader.py is the build tool that writes the file; it is not a runtime reader.
BUILD_TOOLS = {"loader.py"}


def test_no_runtime_module_outside_evaluation_names_the_answer_key_file():
    for p in modules_outside_evaluation():
        if p.name in BUILD_TOOLS:
            continue
        text = p.read_text()
        assert "answer_key.db" not in text.replace("NO path to answer_key.db", "").replace(
            "case_inputs.db and answer_key.db", ""), p


def test_config_exposes_no_answer_key_path(monkeypatch):
    from loss_mit import config
    public = [n for n in dir(config) if not n.startswith("_")]
    assert not any("answer" in n.lower() for n in public)
    monkeypatch.setenv("LOSS_MIT_BUILT_DIR", "/tmp/x")
    assert "answer" not in str(config.case_inputs_path()).lower()
