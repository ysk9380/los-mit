import hashlib
import sqlite3

import pytest

from loss_mit.data.case_repository import CaseRepository, ReadOnlyViolation


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.mark.parametrize("sql", [
    "insert into cases(case_id) values ('X')",
    "update cases set investor='X'",
    "delete from cases",
    "drop table cases",
    "create table t(a)",
])
def test_writes_refused_and_logged(built_env, sql):
    before = sha(built_env / "case_inputs.db")
    repo = CaseRepository(caller="test")
    with pytest.raises(ReadOnlyViolation):
        repo.execute(sql)
    assert sha(built_env / "case_inputs.db") == before
    with sqlite3.connect(built_env / "access_log.db") as c:
        assert c.execute("select count(*) from access_log where action='write_attempt'").fetchone()[0] >= 1


def test_database_itself_is_readonly(built_env):
    repo = CaseRepository()
    with pytest.raises(sqlite3.OperationalError):
        repo._conn.execute("insert into cases(case_id) values ('X')")
