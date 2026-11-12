"""Append-only, hash-chained audit log (spec 003 FR-028 to FR-030).

One global chain: every row stores the hash of the row before it, so an edited, removed or inserted row breaks
`verify()`. SQLite triggers refuse UPDATE and DELETE through any connection that opens this file with the triggers
in place. Someone with file access can still drop the triggers and edit; `verify()` then shows the break.
Rows that carry a `call_key` are idempotent: appending the same key again returns the existing row (this is what lets
a graph node re-run after an interrupt without logging twice).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

KINDS = {"NODE_START", "NODE_END", "TOOL_CALL", "LLM_CALL", "RULE_REF", "CITATION", "FLAG", "REFUSAL",
         "REVIEWER_ACTION", "INTERRUPT", "RESUME", "STATE", "INPUT", "AGENT_STEP", "AGENT_STOP"}

SCHEMA = """
create table if not exists audit_entry (
  seq integer primary key autoincrement,
  case_id text not null, ts text not null, kind text not null, node text, name text,
  input_json text, output_json text, rule_refs text, citations text, call_key text,
  prev_hash text not null, entry_hash text not null
);
create unique index if not exists ux_audit_call_key on audit_entry(call_key) where call_key is not null;
create index if not exists ix_audit_case on audit_entry(case_id, seq);
create trigger if not exists audit_no_update before update on audit_entry
begin select raise(abort, 'audit log is append-only: update refused'); end;
create trigger if not exists audit_no_delete before delete on audit_entry
begin select raise(abort, 'audit log is append-only: delete refused'); end;
"""

GENESIS = "0" * 64


class LogIntegrityError(RuntimeError):
    def __init__(self, seq: int | None, message: str):
        super().__init__(f"audit log integrity problem at seq {seq}: {message}")
        self.seq = seq


def to_jsonable(o: Any) -> Any:
    """Deterministic JSON-able form (Decimal and dates as strings, pydantic and dataclasses expanded)."""
    import dataclasses
    import enum
    from datetime import date

    if o is None or isinstance(o, (bool, int, str)):
        return o
    if isinstance(o, float):
        return o
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, enum.Enum):
        return o.value
    if hasattr(o, "model_dump"):
        return to_jsonable(o.model_dump(mode="json"))
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return to_jsonable(dataclasses.asdict(o))
    if isinstance(o, dict):
        return {str(k): to_jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set, frozenset)):
        return [to_jsonable(v) for v in (sorted(o, key=str) if isinstance(o, (set, frozenset)) else o)]
    return str(o)


def dumps(o: Any) -> str:
    return json.dumps(to_jsonable(o), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(prev: str, case_id, ts, kind, node, name, inp, out, refs, cites, call_key) -> str:
    body = json.dumps([prev, case_id, ts, kind, node, name, inp, out, refs, cites, call_key],
                      separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(body.encode()).hexdigest()


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._c = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._c.row_factory = sqlite3.Row
        self._c.executescript(SCHEMA)

    def close(self) -> None:
        self._c.close()

    # ---- writing ------------------------------------------------------------------------------------------
    def append(self, case_id: str, kind: str, node: str | None = None, name: str | None = None,
               input: Any = None, output: Any = None, rule_refs: Any = None, citations: Any = None,
               call_key: str | None = None) -> int:
        if kind not in KINDS:
            raise ValueError(f"unknown audit kind {kind}")
        inp = dumps(input) if input is not None else None
        out = dumps(output) if output is not None else None
        refs = dumps(rule_refs) if rule_refs else None
        cites = dumps(citations) if citations else None
        with self._lock:
            self._c.execute("begin immediate")
            try:
                if call_key:
                    row = self._c.execute("select seq from audit_entry where call_key=?", (call_key,)).fetchone()
                    if row:
                        self._c.execute("commit")
                        return int(row["seq"])
                last = self._c.execute("select entry_hash from audit_entry order by seq desc limit 1").fetchone()
                prev = last["entry_hash"] if last else GENESIS
                ts = datetime.now(timezone.utc).isoformat(timespec="microseconds")
                h = _hash(prev, case_id, ts, kind, node, name, inp, out, refs, cites, call_key)
                cur = self._c.execute(
                    "insert into audit_entry(case_id, ts, kind, node, name, input_json, output_json, rule_refs,"
                    " citations, call_key, prev_hash, entry_hash) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (case_id, ts, kind, node, name, inp, out, refs, cites, call_key, prev, h))
                self._c.execute("commit")
                return int(cur.lastrowid)
            except Exception:
                self._c.execute("rollback")
                raise

    def update_entry(self, seq: int, **fields) -> None:
        """The system offers no edit. An attempt is refused by the database and logged as a REFUSAL."""
        self._attempt("update", seq, f"update audit_entry set {', '.join(f'{k}=?' for k in fields)} where seq=?",
                      (*fields.values(), seq))

    def delete_entry(self, seq: int) -> None:
        self._attempt("delete", seq, "delete from audit_entry where seq=?", (seq,))

    def _attempt(self, what: str, seq: int, sql: str, params: tuple) -> None:
        row = self._c.execute("select case_id from audit_entry where seq=?", (seq,)).fetchone()
        case_id = row["case_id"] if row else "UNKNOWN"
        try:
            self._c.execute(sql, params)
        except sqlite3.DatabaseError as e:
            self.append(case_id, "REFUSAL", "audit", f"{what}_audit_entry", {"seq": seq}, {"refused": str(e)})
            raise PermissionError(f"audit log is append-only: {what} refused") from e

    # ---- reading ------------------------------------------------------------------------------------------
    def entries(self, case_id: str | None = None, kind: str | None = None, node: str | None = None) -> list[dict]:
        sql, p = "select * from audit_entry where 1=1", []
        if case_id:
            sql += " and case_id=?"
            p.append(case_id)
        if kind:
            sql += " and kind=?"
            p.append(kind)
        if node:
            sql += " and node=?"
            p.append(node)
        rows = [dict(r) for r in self._c.execute(sql + " order by seq", p)]
        for r in rows:
            for k in ("input_json", "output_json", "rule_refs", "citations"):
                r[k.replace("_json", "")] = json.loads(r[k]) if r[k] else None
        return rows

    def by_call_key(self, call_key: str) -> dict | None:
        r = self._c.execute("select * from audit_entry where call_key=?", (call_key,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["output"] = json.loads(d["output_json"]) if d["output_json"] else None
        d["input"] = json.loads(d["input_json"]) if d["input_json"] else None
        return d

    def verify(self) -> int | None:
        """Recompute the whole chain. Returns the first broken seq, or None when intact."""
        prev, expect_seq = GENESIS, None
        for r in self._c.execute("select * from audit_entry order by seq"):
            if expect_seq is not None and r["seq"] != expect_seq:
                return expect_seq  # a row is missing
            expect_seq = r["seq"] + 1
            if r["prev_hash"] != prev:
                return int(r["seq"])
            h = _hash(prev, r["case_id"], r["ts"], r["kind"], r["node"], r["name"], r["input_json"],
                      r["output_json"], r["rule_refs"], r["citations"], r["call_key"])
            if h != r["entry_hash"]:
                return int(r["seq"])
            prev = r["entry_hash"]
        return None

    def check(self) -> None:
        bad = self.verify()
        if bad is not None:
            raise LogIntegrityError(bad, "hash chain broken")
