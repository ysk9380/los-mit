from datetime import date
from decimal import Decimal as D

import pytest

from loss_mit.rules.expr import MISSING, Context, Unknown, evaluate, validate_expr


def ev(node, facts=None, params=None, derived=None):
    return evaluate(node, Context(facts or {}, params or {}, derived or {}))


C = lambda v: {"const": v}
F = lambda n: {"fact": n}
P = lambda n: {"param": n}
O = lambda op, *a: {"op": op, "args": list(a)}


@pytest.mark.parametrize("op,a,b,exp", [
    ("eq", 1, 1, True), ("eq", 1, 2, False), ("ne", 1, 2, True),
    ("lt", 1, 2, True), ("lt", 2, 2, False), ("lte", 2, 2, True), ("lte", 3, 2, False),
    ("gt", 3, 2, True), ("gt", 2, 2, False), ("gte", 2, 2, True), ("gte", 1, 2, False),
])
def test_comparisons(op, a, b, exp):
    assert ev(O(op, C(a), C(b))) is exp


def test_strings_and_in():
    assert ev(O("eq", C("A"), C("A"))) is True
    assert ev(O("in", C("B"), C(["A", "B"]))) is True
    assert ev(O("in", C("Z"), C(["A", "B"]))) is False


@pytest.mark.parametrize("op,args,exp", [
    ("add", [1, 2, 3], D(6)), ("sub", [10, 3, 2], D(5)), ("mul", [2, 3, 4], D(24)),
    ("min", [3, 1, 2], D(1)), ("max", [3, 1, 2], D(3)),
])
def test_arithmetic(op, args, exp):
    assert ev(O(op, *[C(a) for a in args])) == exp


def test_div_and_ceil():
    assert ev(O("div", C(1), C(4))) == D("0.25")
    assert ev(O("ceil", C(D("6.01")))) == D(7)
    assert ev(O("ceil", C(D("6")))) == D(6)


def test_division_by_zero_is_undecidable():
    r = ev(O("div", C(1), C(0)))
    assert isinstance(r, Unknown) and "division by zero" in r.reason


def test_dates():
    d1, d2 = date(2025, 1, 31), date(2026, 1, 30)
    assert ev(O("months_between", F("a"), F("b")), {"a": d1, "b": d2}) == D(11)
    assert ev(O("months_between", F("a"), F("b")), {"a": date(2025, 1, 15), "b": date(2026, 1, 15)}) == D(12)
    assert ev(O("days_between", F("a"), F("b")), {"a": date(2026, 1, 1), "b": date(2026, 1, 31)}) == D(30)
    assert ev(O("add_months", F("a"), C(1)), {"a": date(2026, 1, 31)}) == date(2026, 2, 28)


def test_facts_params_and_derived():
    assert ev(O("gt", F("x"), P("limit")), {"x": D(5)}, {"limit": D(3)}) is True
    assert ev(F("ratio"), {"a": D(1), "b": D(4)}, {}, {"ratio": O("div", F("a"), F("b"))}) == D("0.25")


def test_missing_fact_undecidable_and_named():
    r = ev(O("gt", F("x"), C(1)), {"x": MISSING})
    assert isinstance(r, Unknown) and r.missing == frozenset({"x"})
    r = ev(O("gt", F("nope"), C(1)))
    assert isinstance(r, Unknown) and "nope" in r.missing


def test_all_any_tri_state():
    unk = O("gt", F("x"), C(1))
    facts = {"x": MISSING}
    assert ev(O("all", C(False), unk), facts) is False        # decidable false
    assert isinstance(ev(O("all", C(True), unk), facts), Unknown)
    assert ev(O("any", C(True), unk), facts) is True          # decidable true
    assert isinstance(ev(O("any", C(False), unk), facts), Unknown)
    assert ev(O("not", C(True))) is False
    assert isinstance(ev(O("not", unk), facts), Unknown)


def test_is_null():
    assert ev(O("is_null", F("x")), {"x": None}) is True
    assert ev(O("is_null", F("x")), {"x": MISSING}) is True
    assert ev(O("is_null", F("x")), {"x": D(1)}) is False


def test_null_value_is_undecidable_in_comparison():
    assert isinstance(ev(O("gt", F("x"), C(1)), {"x": None}), Unknown)


def test_reads_are_recorded():
    ctx = Context({"x": D(2), "y": D(3)}, {})
    evaluate(O("gt", F("x"), C(1)), ctx)
    assert ctx.reads == {"x": D(2)}


def test_unknown_operator_rejected_by_validator():
    assert validate_expr({"op": "system", "args": []})
    assert validate_expr({"op": "eq", "args": [C(1)]})            # wrong arity
    assert validate_expr({"fact": 5})
    assert not validate_expr(O("eq", C(1), C(1)))


def test_code_like_strings_are_never_executed():
    evil = "__import__('os').system('echo hi')"
    assert ev(O("eq", C(evil), C(evil))) is True               # just a string
    assert validate_expr({"op": "eval", "args": [C(evil)]})     # not an operator
