import shutil
import sqlite3

import pytest

from loss_mit.audit.log import AuditLog


@pytest.fixture()
def log(tmp_path):
    return AuditLog(tmp_path / "audit.db")


def test_append_and_read_in_order(log):
    for i in range(5):
        log.append("C1", "TOOL_CALL", "n", f"t{i}", {"i": i}, {"ok": True})
    assert [e["name"] for e in log.entries("C1")] == [f"t{i}" for i in range(5)]
    assert log.verify() is None


def test_update_and_delete_refused_by_database(log):
    seq = log.append("C1", "STATE", "n", "x", {}, {})
    with pytest.raises(sqlite3.DatabaseError):
        log._c.execute("update audit_entry set name='y' where seq=?", (seq,))
    with pytest.raises(sqlite3.DatabaseError):
        log._c.execute("delete from audit_entry where seq=?", (seq,))


def test_application_level_attempt_is_logged_as_refusal(log):
    seq = log.append("C1", "STATE", "n", "x", {}, {})
    with pytest.raises(PermissionError):
        log.update_entry(seq, name="tampered")
    with pytest.raises(PermissionError):
        log.delete_entry(seq)
    refusals = log.entries("C1", kind="REFUSAL")
    assert len(refusals) == 2 and log.verify() is None
    assert log.entries("C1")[0]["name"] == "x"


def _tamper(path, sql):
    c = sqlite3.connect(path)
    c.execute("drop trigger audit_no_update")
    c.execute("drop trigger audit_no_delete")
    c.execute(sql)
    c.commit()
    c.close()


def test_verify_detects_edited_row(tmp_path):
    p = tmp_path / "a.db"
    log = AuditLog(p)
    for i in range(4):
        log.append("C1", "TOOL_CALL", "n", f"t{i}", {"i": i}, {})
    log.close()
    cp = tmp_path / "copy.db"
    shutil.copy(p, cp)
    _tamper(cp, "update audit_entry set output_json='{\"ok\":false}' where seq=2")
    assert AuditLog(cp).verify() == 2


def test_verify_detects_deleted_row(tmp_path):
    p = tmp_path / "a.db"
    log = AuditLog(p)
    for i in range(4):
        log.append("C1", "TOOL_CALL", "n", f"t{i}", {"i": i}, {})
    log.close()
    cp = tmp_path / "copy.db"
    shutil.copy(p, cp)
    _tamper(cp, "delete from audit_entry where seq=2")
    assert AuditLog(cp).verify() == 2


def test_call_key_is_idempotent(log):
    a = log.append("C1", "TOOL_CALL", "n", "t", {}, {"v": 1}, call_key="k1")
    b = log.append("C1", "TOOL_CALL", "n", "t", {}, {"v": 2}, call_key="k1")
    assert a == b and len(log.entries("C1")) == 1
    assert log.by_call_key("k1")["output"] == {"v": 1}


def test_decimal_and_date_are_serialised(log):
    from datetime import date
    from decimal import Decimal
    log.append("C1", "TOOL_CALL", "n", "t", {"d": date(2026, 1, 2)}, {"m": Decimal("1.50")})
    e = log.entries("C1")[0]
    assert e["input"] == {"d": "2026-01-02"} and e["output"] == {"m": "1.50"}
