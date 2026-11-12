import sqlite3

from loss_mit.data.access_log import DDL
from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository


def _repo(built, tmp_path):
    out, _ = built
    return AnswerKeyRepository(out / "answer_key.db", access_log=tmp_path / "log.db")


def test_development_answers_160(built, tmp_path):
    r = _repo(built, tmp_path)
    assert len(r.development_answers()) == 160
    assert r.development_answers("LM-2026-00001")[0]["case_id"] == "LM-2026-00001"
    assert not [a for a in r.development_answers() if a.get("dataset_split") == "HOLDOUT"]


def test_score_held_out_returns_scores_not_answers(built, tmp_path):
    out, _ = built
    r = _repo(built, tmp_path)
    with sqlite3.connect(out / "answer_key.db") as c:
        gt = c.execute("select case_id, expected_decision, expected_option, expected_post_workout_piti, "
                       "expected_rule_ids, expected_letter from ground_truth where dataset_split='HOLDOUT'").fetchall()
    perfect = {g[0]: {"decision": g[1], "option": g[2],
                      "payment": float(g[3]) if g[3] else None} for g in gt}
    res = r.score_held_out(perfect)
    assert res["cases"] == 60 and res["scored"] == 60
    assert res["correct"] == {"decision": 60, "option": 60, "payment": 60}
    blob = repr(res)
    for g in gt:
        for v in g[1:]:
            if v and len(str(v)) > 8:
                assert str(v) not in blob
    wrong = r.score_held_out({g[0]: {"decision": "X", "option": "Y", "payment": 1.0} for g in gt})
    assert wrong["correct"]["decision"] == 0


def test_log_has_no_expected_values(built, tmp_path):
    r = _repo(built, tmp_path)
    r.score_held_out({})
    with sqlite3.connect(tmp_path / "log.db") as c:
        rows = c.execute("select * from access_log").fetchall()
    assert rows and all("APPROVE" not in str(x) and "DENY" not in str(x) for x in rows)
