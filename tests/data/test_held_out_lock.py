import sqlite3

import pytest

from loss_mit.data.case_repository import AccessDenied, CaseNotFound, CaseRepository
from loss_mit.data.reads import get_case_snapshot, get_loan, list_cases


@pytest.fixture()
def held_ids(built):
    out, _ = built
    with sqlite3.connect(out / "case_inputs.db") as c:
        return [r[0] for r in c.execute("select case_id from cases where dataset_split='HOLDOUT' order by case_id")]


def test_denied_text_identical_to_unknown(built_env, held_ids):
    with pytest.raises(CaseNotFound) as a:
        get_loan(held_ids[0])
    with pytest.raises(CaseNotFound) as b:
        get_loan("LM-2026-99999")
    msgs = (str(a.value).replace(held_ids[0], "X"), str(b.value).replace("LM-2026-99999", "X"))
    assert msgs[0] == msgs[1]


def test_all_60_denied_in_default_mode(built_env, held_ids):
    assert len(held_ids) == 60
    for cid in held_ids:
        with pytest.raises(CaseNotFound):
            get_case_snapshot(cid)


def test_list_holdout_denied_and_dev_list_excludes_holdout(built_env, held_ids):
    with pytest.raises(AccessDenied):
        list_cases(split="HOLDOUT")
    assert not ({c.case_id for c in list_cases()} & set(held_ids))


def test_denials_logged_with_hashed_ref(built_env, held_ids):
    with pytest.raises(CaseNotFound):
        get_loan(held_ids[1])
    with sqlite3.connect(built_env / "access_log.db") as c:
        rows = c.execute("select case_ref, allowed, reason from access_log where action='read_denied'").fetchall()
    assert rows
    assert all(r[0].startswith("h:") and r[1] == 0 for r in rows)
    assert not any(held_ids[1] in str(r) for r in rows)


def test_evaluation_mode_allows_and_logs(built_env, held_ids, monkeypatch):
    monkeypatch.setenv("LOSS_MIT_EVALUATION_MODE", "on")
    snap = get_case_snapshot(held_ids[0])
    assert snap.case.case_id == held_ids[0]
    assert len(list_cases(split="HOLDOUT")) == 60
    with sqlite3.connect(built_env / "access_log.db") as c:
        n = c.execute("select count(*) from access_log where action='holdout_read' and allowed=1").fetchone()[0]
    assert n >= 1


def test_mode_cannot_be_set_by_a_caller_argument(built_env, held_ids):
    with pytest.raises(TypeError):
        CaseRepository(evaluation_mode=True)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        get_loan(held_ids[0], evaluation_mode=True)  # type: ignore[call-arg]
