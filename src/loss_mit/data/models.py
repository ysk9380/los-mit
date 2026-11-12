"""Pydantic read models generated from the contract's input columns only."""
from __future__ import annotations

import json
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, create_model

from .contract import INPUT_CLASSES, Contract, load_contract

DEFAULT_CONTRACT = Path(__file__).resolve().parents[3] / "config" / "data_contract.yaml"
_TYPES = {"string": str, "decimal": float, "integer": int, "boolean": bool, "date": date, "datetime": datetime}

# table -> model name
MODEL_TABLES = {
    "cases": "CaseSummary", "loans": "LoanFacts", "borrowers": "BorrowerFacts",
    "applications": "ApplicationAsSubmitted", "income": "IncomeLine", "payment_history": "PaymentRecord",
    "prior_workouts": "PriorWorkout", "documents": "DocumentRecordBase", "compliance_clock": "ComplianceDates",
    "properties": "PropertyFacts", "contact_history": "ContactRecord",
}


@lru_cache(maxsize=1)
def contract() -> Contract:
    return load_contract(DEFAULT_CONTRACT)


def _make(table: str, name: str) -> type[BaseModel]:
    tab = contract().tables[table]
    fields: dict[str, Any] = {}
    for c in tab.visible():
        t = _TYPES.get(tab.columns[c].dtype, str)
        fields[c] = (Optional[t], None)
    return create_model(name, __config__=ConfigDict(extra="forbid", frozen=True), **fields)


_models = {name: _make(t, name) for t, name in MODEL_TABLES.items()}
CaseSummary = _models["CaseSummary"]
LoanFacts = _models["LoanFacts"]
BorrowerFacts = _models["BorrowerFacts"]
ApplicationAsSubmitted = _models["ApplicationAsSubmitted"]
IncomeLine = _models["IncomeLine"]
PaymentRecord = _models["PaymentRecord"]
PriorWorkout = _models["PriorWorkout"]
ComplianceDates = _models["ComplianceDates"]
PropertyFacts = _models["PropertyFacts"]
ContactRecord = _models["ContactRecord"]
_DocBase = _models["DocumentRecordBase"]


class DocumentRecord(_DocBase):  # type: ignore[valid-type, misc]
    """Document as OCR-style output. extracted_fields is parsed from extracted_fields_json."""
    extracted_fields: Optional[dict] = None
    page_citation: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "DocumentRecord":
        raw = row.get("extracted_fields_json")
        parsed = json.loads(raw) if raw else None
        return cls(**row, extracted_fields=parsed,
                   page_citation=(parsed or {}).get("page_citation"))


class CaseSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)
    case: CaseSummary  # type: ignore[valid-type]
    loan: LoanFacts  # type: ignore[valid-type]
    property: Optional[PropertyFacts] = None  # type: ignore[valid-type]
    borrowers: list[BorrowerFacts]  # type: ignore[valid-type]
    application: ApplicationAsSubmitted  # type: ignore[valid-type]
    income: list[IncomeLine]  # type: ignore[valid-type]
    payments: list[PaymentRecord]  # type: ignore[valid-type]
    prior_workouts: list[PriorWorkout]  # type: ignore[valid-type]
    documents: list[DocumentRecord]
    compliance: ComplianceDates  # type: ignore[valid-type]


def answer_fields_in_models() -> set[tuple[str, str]]:
    """(table, column) of every DERIVED_ANSWER/AUDIT column that appears as a model field. Must be empty."""
    bad = set()
    c = contract()
    for table, name in MODEL_TABLES.items():
        fields = set(_models[name].model_fields)
        for col, spec in c.tables[table].columns.items():
            if spec.cls not in INPUT_CLASSES and col in fields:
                bad.add((table, col))
    return bad
