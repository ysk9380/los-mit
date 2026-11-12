import sqlite3


def q(path, sql):
    with sqlite3.connect(path) as c:
        return c.execute(sql).fetchall()


def test_counts_and_splits(built):
    out, _ = built
    i, a = out / "case_inputs.db", out / "answer_key.db"
    assert q(i, "select count(*) from cases")[0][0] == 220
    assert q(i, "select count(*) from loans")[0][0] == 220
    assert q(a, "select count(*) from ground_truth")[0][0] == 220
    assert dict(q(i, "select dataset_split,count(*) from cases group by 1")) == {"DEVELOPMENT": 160, "HOLDOUT": 60}
    sc = dict(q(a, "select case when scenario_code in ('S10','S11') then 'stretch' else 'core' end || dataset_split, count(*)"
                   " from ground_truth group by 1"))
    assert sc == {"coreDEVELOPMENT": 140, "stretchDEVELOPMENT": 20, "coreHOLDOUT": 60}


def test_documents_split_between_inputs_and_answer_key(built):
    out, _ = built
    assert q(out / "case_inputs.db", "select count(*) from documents")[0][0] == 1674
    assert q(out / "answer_key.db", "select count(*) from missing_documents")[0][0] == 58
    assert q(out / "case_inputs.db", "select count(*) from documents")[0][0] + 58 == 1732


def test_every_case_has_one_ground_truth_row(built):
    out, _ = built
    a = out / "answer_key.db"
    assert q(a, "select count(distinct case_id) from ground_truth")[0][0] == 220
