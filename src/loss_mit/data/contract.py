"""Data contract: classify every source column; gate the loader."""
from __future__ import annotations

import csv
from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, model_validator


class ColumnClass(str, Enum):
    SUBMITTED = "SUBMITTED"
    SERVICING_RECORD = "SERVICING_RECORD"
    DERIVED_ANSWER = "DERIVED_ANSWER"
    AUDIT = "AUDIT"


INPUT_CLASSES = {ColumnClass.SUBMITTED, ColumnClass.SERVICING_RECORD}


class ContractError(Exception):
    """Contract gate failure (loader exit code 2)."""


class Column(BaseModel):
    # `class` is a Python keyword
    cls: ColumnClass
    note: str = ""
    dtype: str = "string"

    @model_validator(mode="before")
    @classmethod
    def _rename(cls, v):
        if isinstance(v, dict) and "class" in v:
            v = {**v, "cls": v["class"]}
            v.pop("class")
        return v


class RowFilter(BaseModel):
    column: str
    exclude_values: list[str]
    excluded_table: str


class Table(BaseModel):
    destination: str  # inputs | answer_key
    key: list[str] = []
    columns: dict[str, Column]
    row_filter: RowFilter | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.destination not in ("inputs", "answer_key"):
            raise ValueError(f"bad destination {self.destination}")
        if self.destination == "answer_key":
            bad = [c for c, col in self.columns.items() if col.cls in INPUT_CLASSES]
            # whole-table answer_key tables may only hold answer/audit classes
            if bad:
                raise ValueError(f"answer_key table has input-class columns: {bad}")
        return self

    def visible(self) -> list[str]:
        return [c for c, col in self.columns.items() if col.cls in INPUT_CLASSES]

    def hidden(self) -> list[str]:
        return [c for c, col in self.columns.items() if col.cls not in INPUT_CLASSES]


class Contract(BaseModel):
    version: int
    source_package: str
    reviewed_by: str | None = None
    reviewed_on: str | None = None
    tables: dict[str, Table]

    def input_columns(self, table: str) -> list[str]:
        t = self.tables[table]
        return t.visible() if t.destination == "inputs" else []

    def derived_answer_columns(self) -> set[tuple[str, str]]:
        return {(t, c) for t, tab in self.tables.items() for c, col in tab.columns.items()
                if col.cls in (ColumnClass.DERIVED_ANSWER, ColumnClass.AUDIT)}


def load_contract(path: str | Path) -> Contract:
    return Contract.model_validate(yaml.safe_load(Path(path).read_text()))


def validate_contract(contract: Contract, source: Path, strict: bool = False) -> None:
    """Every dictionary column and CSV header classified exactly once. Raises ContractError."""
    problems: list[str] = []
    dictionary: dict[str, set[str]] = {}
    with open(source / "_data_dictionary.csv", newline="") as f:
        for r in csv.DictReader(f):
            dictionary.setdefault(r["table"], set()).add(r["column"])

    for t, cols in dictionary.items():
        if t not in contract.tables:
            problems.append(f"table not in contract: {t}")
            continue
        listed = set(contract.tables[t].columns)
        for c in sorted(cols - listed):
            problems.append(f"unclassified column: {t}.{c}")
        for c in sorted(listed - cols):
            problems.append(f"contract column not in data dictionary: {t}.{c}")
        csv_path = source / f"{t}.csv"
        if csv_path.exists():
            with open(csv_path, newline="") as f:
                header = next(csv.reader(f))
            for c in header:
                if c not in listed:
                    problems.append(f"unclassified CSV column: {t}.{c}")
    for t in contract.tables:
        if t not in dictionary:
            problems.append(f"contract table not in data dictionary: {t}")
    if strict and not contract.reviewed_by:
        problems.append("contract not reviewed: reviewed_by is empty (strict mode)")
    if problems:
        raise ContractError("\n".join(problems))
