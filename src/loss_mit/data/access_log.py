"""Append-only access log in its own file (so case_inputs.db stays read-only).

Never stores answer values. Held-out and unknown case ids are stored hashed so
the log itself does not reveal which ids are held-out.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .. import config

DDL = """create table if not exists access_log(
  id integer primary key autoincrement, ts text not null, caller text not null,
  action text not null, case_ref text, allowed integer not null, reason text)"""


def hash_ref(case_id: str) -> str:
    return "h:" + hashlib.sha256(case_id.encode()).hexdigest()[:16]


def log_access(action: str, case_ref: str | None, allowed: bool, reason: str = "",
               caller: str = "unspecified", path: Path | None = None) -> None:
    p = path or config.access_log_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(p) as c:
        c.execute(DDL)
        c.execute("insert into access_log(ts,caller,action,case_ref,allowed,reason) values (?,?,?,?,?,?)",
                  (datetime.now(timezone.utc).isoformat(), caller, action, case_ref, int(allowed), reason))
