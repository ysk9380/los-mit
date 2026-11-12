import sqlite3


def test_fk_check_clean_and_case_sets_equal(built):
    out, _ = built
    for db in ("case_inputs.db", "answer_key.db"):
        with sqlite3.connect(out / db) as c:
            assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    with sqlite3.connect(out / "case_inputs.db") as c:
        a = {r[0] for r in c.execute("select case_id from cases")}
    with sqlite3.connect(out / "answer_key.db") as c:
        b = {r[0] for r in c.execute("select case_id from ground_truth")}
    assert a == b and len(a) == 220
