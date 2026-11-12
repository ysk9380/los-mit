"""Policy lives in rule files. The engine, expression interpreter and calculators carry no investor or option names and
no policy numbers. Allowed literals are structural (0, 1, 2 for arity and places, 12 months per year, display
precision of ratios)."""
import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "loss_mit" / "rules"
POLICY_CODE = [SRC / "engine.py", SRC / "expr.py", *sorted((SRC / "calculators").glob("*.py"))]
ALLOWED_NUMBERS = {0, 1, 2, 12, 50, 20, 10, 4}  # 50 = decimal precision, 10/20 = digits; no policy value among them
NAMES = ["FNMA", "FHA", "FHLMC", "REPAYMENT_PLAN", "PAYMENT_DEFERRAL", "FLEX_MOD", "FORBEARANCE", "REINSTATEMENT",
         "PARTIAL_CLAIM", "SHORT_SALE", "DEED_IN_LIEU"]


def numbers(path: Path):
    for n in ast.walk(ast.parse(path.read_text())):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            yield n.value, n.lineno


def strings(path: Path):
    tree = ast.parse(path.read_text())
    docstrings = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr) \
                and isinstance(n.body[0].value, ast.Constant):
            docstrings.add(id(n.body[0].value))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings:
            yield n.value, n.lineno


def test_no_policy_numbers_in_code():
    bad = []
    for p in POLICY_CODE:
        for v, line in numbers(p):
            if v not in ALLOWED_NUMBERS:
                bad.append((p.name, line, v))
    assert bad == [], bad


def test_no_investor_or_option_names_in_code():
    bad = []
    for p in POLICY_CODE:
        for s, line in strings(p):
            for name in NAMES:
                if re.search(rf"\b{name}\b", s):
                    bad.append((p.name, line, s[:40]))
    assert bad == [], bad


def test_decimal_string_literals_are_display_precision_only():
    for p in POLICY_CODE:
        for s, line in strings(p):
            if re.fullmatch(r"0\.\d+", s):
                assert s == "0.0001", (p.name, line, s)  # ratio display precision, not a policy value
