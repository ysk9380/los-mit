import csv
import hashlib

from loss_mit.data.load import main


def _write(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def _read(path):
    return list(csv.DictReader(open(path)))


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _run(src, out, contract):
    return main(["--source", str(src), "--out", str(out), "--contract", str(contract)])


def test_missing_file_exit_3_and_built_unchanged(source, source_copy, contract_path, tmp_path):
    out = tmp_path / "o"
    assert _run(source, out, contract_path) == 0
    before = _sha(out / "case_inputs.db")
    (source_copy / "payment_history.csv").unlink()
    assert _run(source_copy, out, contract_path) == 3
    assert _sha(out / "case_inputs.db") == before


def test_missing_column_exit_2_or_3(source_copy, contract_path, tmp_path):
    rows = _read(source_copy / "loans.csv")
    for r in rows:
        r.pop("current_piti")
    _write(source_copy / "loans.csv", rows)
    # header no longer matches the dictionary contract
    assert _run(source_copy, tmp_path / "o", contract_path) == 3


def test_case_without_answer_key_row_exit_3(source_copy, contract_path, tmp_path):
    rows = _read(source_copy / "ground_truth.csv")[:-1]
    _write(source_copy / "ground_truth.csv", rows)
    assert _run(source_copy, tmp_path / "o", contract_path) == 3


def test_bad_split_label_exit_3(source_copy, contract_path, tmp_path):
    rows = _read(source_copy / "cases.csv")
    rows[0]["dataset_split"] = ""
    _write(source_copy / "cases.csv", rows)
    assert _run(source_copy, tmp_path / "o", contract_path) == 3


def test_wrong_split_counts_exit_3(source_copy, contract_path, tmp_path):
    for name in ("cases", "ground_truth"):
        rows = _read(source_copy / f"{name}.csv")
        for r in rows:
            if r["dataset_split"] == "HOLDOUT":
                r["dataset_split"] = "DEVELOPMENT"
                break
        _write(source_copy / f"{name}.csv", rows)
    assert _run(source_copy, tmp_path / "o", contract_path) == 3
