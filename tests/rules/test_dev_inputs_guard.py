import sqlite3

import pytest

from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository


def _repo(built, tmp_path):
    out, _ = built
    return AnswerKeyRepository(out / "answer_key.db", access_log=tmp_path / "log.db")


def test_holdout_ids_rejected(built, tmp_path):
    out, _ = built
    with sqlite3.connect(out / "answer_key.db") as c:
        held = [r[0] for r in c.execute("select case_id from ground_truth where dataset_split='HOLDOUT'")]
    r = _repo(built, tmp_path)
    for cid in held:
        with pytest.raises(PermissionError):
            r.development_prior_step_inputs(cid)
    assert r.development_workout_terms("LM-2026-00011") == []  # a held-out case returns nothing


def test_dev_inputs_shape(built, tmp_path):
    r = _repo(built, tmp_path)
    x = r.development_prior_step_inputs("LM-2026-00001")
    assert x["hardship_class"] == "TEMPORARY" and x["evaluation_income"]
    assert x["document_findings"]["complete"] is True


def test_workout_terms_only_development(built, tmp_path):
    out, _ = built
    r = _repo(built, tmp_path)
    ids = {w["case_id"] for w in r.development_workout_terms()}
    with sqlite3.connect(out / "answer_key.db") as c:
        held = {x[0] for x in c.execute("select case_id from ground_truth where dataset_split='HOLDOUT'")}
    assert not (ids & held)
