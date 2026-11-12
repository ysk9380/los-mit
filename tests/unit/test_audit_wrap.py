import pytest

from loss_mit.audit.log import AuditLog, LogIntegrityError
from loss_mit.audit.wrap import audited, node_scope


@pytest.fixture()
def log(tmp_path):
    return AuditLog(tmp_path / "a.db")


@audited("double")
def double(x):
    return {"v": x * 2}


@audited("boom")
def boom():
    raise ValueError("bad")


def test_decorated_call_logs_once(log):
    with node_scope(log, "C1", 1, 0, "n"):
        assert double(3) == {"v": 6}
    kinds = [e["kind"] for e in log.entries("C1")]
    assert kinds == ["NODE_START", "TOOL_CALL", "NODE_END"]
    assert log.entries("C1", kind="TOOL_CALL")[0]["output"] == {"v": 6}


def test_exception_is_logged_and_reraised(log):
    with pytest.raises(ValueError):
        with node_scope(log, "C1", 1, 0, "n"):
            boom()
    e = log.entries("C1", kind="TOOL_CALL")[0]
    assert "ValueError" in e["output"]["__error__"]


def test_node_rerun_does_not_double_log(log):
    for _ in range(2):  # same (case, run, step, node) = the node re-runs after an interrupt
        with node_scope(log, "C1", 1, 4, "n"):
            double(1)
            double(2)
    assert len(log.entries("C1", kind="TOOL_CALL")) == 2
    assert len(log.entries("C1", kind="NODE_START")) == 1


def test_replay_serves_from_source_and_does_not_execute(log, tmp_path):
    with node_scope(log, "C1", 1, 0, "n"):
        double(5)
    calls = []

    @audited("double")
    def double2(x):
        calls.append(x)
        return {"v": -1}

    new = AuditLog(tmp_path / "b.db")
    with node_scope(new, "C1", 1, 0, "n", source=log):
        assert double2(5) == {"v": 10}
    assert calls == []


def test_replay_missing_entry_raises(log, tmp_path):
    new = AuditLog(tmp_path / "b.db")
    with pytest.raises(LogIntegrityError):
        with node_scope(new, "C1", 1, 0, "n", source=log):
            double(5)


def test_llm_kind_logged(log):
    @audited("fake_model", kind="LLM_CALL")
    def ask(prompt):
        return {"label": "TEMPORARY", "model": "fake"}

    with node_scope(log, "C1", 1, 0, "n"):
        ask("q")
    e = log.entries("C1", kind="LLM_CALL")[0]
    assert e["output"]["model"] == "fake"


def test_nested_audited_calls_replay_without_shifting_later_keys(log, tmp_path):
    """A parent call that makes audited inner calls, then a later call: replay serves the parent from the log (the
    inner calls do not run) and the later call must still get its own logged result."""
    @audited("inner")
    def inner(x):
        return {"inner": x}

    @audited("outer")
    def outer(x):
        return {"a": inner(x), "b": inner(x + 1)}

    @audited("later")
    def later():
        return {"later": True}

    with node_scope(log, "C1", 1, 0, "n"):
        outer(1)
        later()
    new = AuditLog(tmp_path / "b.db")
    with node_scope(new, "C1", 1, 0, "n", source=log):
        assert outer(1)["b"] == {"inner": 2}
        assert later() == {"later": True}
    names = [e["name"] for e in log.entries("C1", kind="TOOL_CALL")]
    assert names == ["inner", "inner", "outer", "later"]   # a call is logged when it finishes
