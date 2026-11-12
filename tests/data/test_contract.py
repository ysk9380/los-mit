import csv
import shutil

import pytest

from loss_mit.data.contract import ContractError, load_contract, validate_contract
from loss_mit.data.load import main


def test_every_dictionary_column_is_classified(source, contract_path):
    c = load_contract(contract_path)
    validate_contract(c, source)
    n = sum(len(t.columns) for t in c.tables.values())
    with open(source / "_data_dictionary.csv") as f:
        assert n == sum(1 for _ in csv.DictReader(f))


def test_unclassified_column_fails_gate_exit_2(source_copy, contract_path, tmp_path, capsys):
    # add a new column to the dictionary and CSV that the contract does not know
    d = source_copy / "_data_dictionary.csv"
    rows = list(csv.DictReader(open(d)))
    rows.append({**rows[0], "table": "loans", "column": "brand_new_answer"})
    with open(d, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    code = main(["--source", str(source_copy), "--out", str(tmp_path / "o"), "--contract", str(contract_path)])
    assert code == 2
    assert "loans.brand_new_answer" in capsys.readouterr().err


def test_answer_class_column_in_inputs_is_rejected(contract_path):
    import yaml
    raw = yaml.safe_load(open(contract_path))
    raw["tables"]["ground_truth"]["columns"]["case_id"]["class"] = "SERVICING_RECORD"
    from loss_mit.data.contract import Contract
    with pytest.raises(Exception):
        Contract.model_validate(raw)


def test_strict_fails_while_unreviewed(source, contract_path):
    c = load_contract(contract_path)
    if c.reviewed_by:
        pytest.skip("contract already reviewed")
    with pytest.raises(ContractError, match="not reviewed"):
        validate_contract(c, source, strict=True)
