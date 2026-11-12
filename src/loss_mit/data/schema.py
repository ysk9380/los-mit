"""SQLAlchemy table definitions for both databases, derived from the contract."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKeyConstraint, MetaData, PrimaryKeyConstraint, Table, Text, UniqueConstraint

from .contract import Contract

# child table -> (child column, parent table, parent column)
FOREIGN_KEYS = {
    "loans": [("case_id", "cases", "case_id")],
    "applications": [("case_id", "cases", "case_id")],
    "borrowers": [("case_id", "cases", "case_id")],
    "income": [("case_id", "cases", "case_id")],
    "documents": [("case_id", "cases", "case_id")],
    "compliance_clock": [("case_id", "cases", "case_id")],
    "payment_history": [("case_id", "cases", "case_id")],
    "contact_history": [("case_id", "cases", "case_id")],
    "properties": [("loan_number", "loans", "loan_number")],
    "prior_workouts": [("loan_number", "loans", "loan_number")],
}
UNIQUE = {"loans": ["loan_number"]}


def build_inputs_metadata(contract: Contract) -> MetaData:
    md = MetaData()
    for name, tab in contract.tables.items():
        if tab.destination != "inputs":
            continue
        cols = tab.visible()
        args: list = [Column(c, Text) for c in cols]
        if name == "cases" or tab.key:
            if all(k in cols for k in tab.key):
                args.append(PrimaryKeyConstraint(*tab.key))
        for u in UNIQUE.get(name, []):
            args.append(UniqueConstraint(u))
        for child, parent, pcol in FOREIGN_KEYS.get(name, []):
            args.append(ForeignKeyConstraint([child], [f"{parent}.{pcol}"]))
        Table(name, md, *args)
    return md


def build_answer_metadata(contract: Contract) -> MetaData:
    md = MetaData()
    for name, tab in contract.tables.items():
        if tab.destination == "answer_key":
            args: list = [Column(c, Text) for c in tab.columns]
            if name == "ground_truth":
                args.append(PrimaryKeyConstraint("case_id"))
            Table(name, md, *args)
        else:
            hidden = tab.hidden()
            if hidden:
                keycols = tab.key or []
                cols = list(dict.fromkeys(keycols + hidden))
                args = [Column(c, Text) for c in cols]
                if keycols:
                    args.append(PrimaryKeyConstraint(*keycols))
                Table(f"{name}_hidden", md, *args)
            if tab.row_filter:
                Table(tab.row_filter.excluded_table, md, *[Column(c, Text) for c in tab.columns])
    return md
