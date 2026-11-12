"""Build case_inputs.db and answer_key.db from the canonical CSV folder."""
from __future__ import annotations

import csv
import hashlib
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

from sqlalchemy import create_engine, event, insert, text
from sqlalchemy.exc import IntegrityError

from .contract import Contract, ContractError, load_contract, validate_contract
from .manifest import write_manifest
from .schema import build_answer_metadata, build_inputs_metadata

EXPECTED_CASES = 220
EXPECTED_SPLIT = {"DEVELOPMENT": 160, "HOLDOUT": 60}
# Stretch scenarios (short sale, deed-in-lieu) are development only.
STRETCH = {"S10", "S11"}


class SourceError(Exception):
    """Source validation failure (loader exit code 3)."""


def _read(source: Path, table: str) -> list[dict]:
    p = source / f"{table}.csv"
    if not p.exists():
        raise SourceError(f"missing source file: {p.name}")
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def _engine(path: Path):
    eng = create_engine(f"sqlite:///{path}")

    @event.listens_for(eng, "connect")
    def _fk(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return eng


def _none(v: str | None):
    return None if v in (None, "") else v


def _content_hash(rows: list[tuple]) -> str:
    h = hashlib.sha256()
    for r in sorted(rows, key=lambda r: tuple("" if x is None else str(x) for x in r)):
        h.update(repr(r).encode())
    return h.hexdigest()


def _validate_source(data: dict[str, list[dict]]) -> None:
    cases, gt = data["cases"], data["ground_truth"]
    if len(cases) != EXPECTED_CASES:
        raise SourceError(f"expected {EXPECTED_CASES} cases, found {len(cases)}")
    case_ids = [r["case_id"] for r in cases]
    if len(set(case_ids)) != len(case_ids):
        raise SourceError("duplicate case_id in cases")
    gt_ids = [r["case_id"] for r in gt]
    if sorted(gt_ids) != sorted(case_ids):
        missing = sorted(set(case_ids) ^ set(gt_ids))[:5]
        raise SourceError(f"cases and ground_truth must have the same case ids (e.g. {missing})")
    for r in cases:
        if r["dataset_split"] not in EXPECTED_SPLIT:
            raise SourceError(f"bad split label {r['dataset_split']!r} for {r['case_id']}")
    gt_split = {r["case_id"]: r["dataset_split"] for r in gt}
    for r in cases:
        if gt_split[r["case_id"]] != r["dataset_split"]:
            raise SourceError(f"split differs between cases and ground_truth for {r['case_id']}")
    counts = {s: sum(1 for r in cases if r["dataset_split"] == s) for s in EXPECTED_SPLIT}
    if counts != EXPECTED_SPLIT:
        raise SourceError(f"split must be {EXPECTED_SPLIT}, found {counts}")
    for r in cases:
        if r["scenario_code"] in STRETCH and r["dataset_split"] != "DEVELOPMENT":
            raise SourceError(f"stretch case {r['case_id']} must be development")


def build(source: Path, out: Path, contract_path: Path, strict: bool = False) -> dict:
    contract: Contract = load_contract(contract_path)
    validate_contract(contract, source, strict=strict)  # ContractError -> exit 2

    data = {t: _read(source, t) for t in contract.tables}
    for t, rows in data.items():
        if rows:
            missing = set(contract.tables[t].columns) - set(rows[0])
            if missing:
                raise SourceError(f"{t}.csv missing columns: {sorted(missing)}")
    _validate_source(data)

    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".build-", dir=out))
    try:
        in_path, ans_path = tmp / "case_inputs.db", tmp / "answer_key.db"
        in_md, ans_md = build_inputs_metadata(contract), build_answer_metadata(contract)
        in_eng, ans_eng = _engine(in_path), _engine(ans_path)
        in_md.create_all(in_eng)
        ans_md.create_all(ans_eng)

        counts: dict[str, dict[str, int]] = {"case_inputs": {}, "answer_key": {}}
        hashes: dict[str, dict[str, str]] = {"case_inputs": {}, "answer_key": {}}
        excluded_by_table: dict[str, int] = {}

        with in_eng.begin() as ic, ans_eng.begin() as ac:
            order = sorted(contract.tables, key=lambda n: {"cases": 0, "loans": 1}.get(n, 2))
            for t in order:
                tab = contract.tables[t]
                rows = data[t]
                if tab.destination == "answer_key":
                    ac.execute(insert(ans_md.tables[t]), [{c: _none(r[c]) for c in tab.columns} for r in rows])
                    continue
                kept, excluded = rows, []
                if tab.row_filter:
                    rf = tab.row_filter
                    kept = [r for r in rows if r[rf.column] not in rf.exclude_values]
                    excluded = [r for r in rows if r[rf.column] in rf.exclude_values]
                    if excluded:
                        ac.execute(insert(ans_md.tables[rf.excluded_table]),
                                   [{c: _none(r[c]) for c in tab.columns} for r in excluded])
                    excluded_by_table[t] = len(excluded)
                vis = tab.visible()
                if kept:
                    ic.execute(insert(in_md.tables[t]), [{c: _none(r[c]) for c in vis} for r in kept])
                hid = tab.hidden()
                hname = f"{t}_hidden"
                if hid and hname in ans_md.tables:
                    cols = list(dict.fromkeys(tab.key + hid))
                    ac.execute(insert(ans_md.tables[hname]), [{c: _none(r[c]) for c in cols} for r in rows])

        # validation inside each file
        for eng, label in ((in_eng, "case_inputs"), (ans_eng, "answer_key")):
            with eng.connect() as c:
                bad = c.execute(text("PRAGMA foreign_key_check")).fetchall()
                if bad:
                    raise SourceError(f"foreign key violations in {label}: {bad[:5]}")
                names = [r[0] for r in c.execute(text(
                    "select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name"))]
                for n in names:
                    rows = c.execute(text(f'select * from "{n}"')).fetchall()
                    counts[label][n] = len(rows)
                    hashes[label][n] = _content_hash([tuple(r) for r in rows])
        with in_eng.connect() as ic, ans_eng.connect() as ac:
            a = {r[0] for r in ic.execute(text("select case_id from cases"))}
            b = {r[0] for r in ac.execute(text("select case_id from ground_truth"))}
            if a != b:
                raise SourceError("case ids differ between case_inputs.db and answer_key.db")
            split = dict(ic.execute(text("select dataset_split, count(*) from cases group by 1")).fetchall())
            if split != EXPECTED_SPLIT:
                raise SourceError(f"split in built store is {split}")
        in_eng.dispose()
        ans_eng.dispose()

        # make the freshly built files read-only before they move into place
        manifest = write_manifest(tmp / "manifest.json", source,
                                  {"case_inputs.db": in_path, "answer_key.db": ans_path},
                                  counts, contract.version, hashes)
        for name in ("case_inputs.db", "answer_key.db", "manifest.json"):
            dest = out / name
            if dest.exists():
                os.chmod(dest, 0o644)
            os.replace(tmp / name, dest)
            os.chmod(dest, 0o444)
        manifest["_excluded"] = excluded_by_table
        manifest["_split"] = split
        return manifest
    except IntegrityError as e:
        raise SourceError(f"integrity violation while loading: {e.orig}") from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
