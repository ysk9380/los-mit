"""CaseRepository: the only reader of case_inputs.db. No path to the answer key exists here."""
from __future__ import annotations

import sqlite3
from typing import Any

from .. import config
from .access_log import hash_ref, log_access


class CaseNotFound(Exception):
    """Unknown id. Also raised for sealed (held-out) cases, with identical text."""

    def __init__(self, case_id: str):
        super().__init__(f"case not found: {case_id}")


class AccessDenied(Exception):
    pass


class ReadOnlyViolation(Exception):
    pass


class CaseRepository:
    def __init__(self, caller: str = "unspecified", db_path=None):
        self.caller = caller
        self._path = db_path or config.case_inputs_path()
        self._conn = sqlite3.connect(f"file:{self._path}?mode=ro", uri=True)
        self._conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self._conn.close()

    # ---- raw access: SELECT only -------------------------------------------------
    def execute(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if not sql.lstrip().lower().startswith(("select", "with")):
            log_access("write_attempt", None, False, "refused: read-only", self.caller)
            raise ReadOnlyViolation("case store is read-only")
        try:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]
        except sqlite3.OperationalError as e:
            if "readonly" in str(e).lower():
                log_access("write_attempt", None, False, "refused: read-only", self.caller)
                raise ReadOnlyViolation("case store is read-only") from e
            raise

    # ---- gating --------------------------------------------------------------------
    def _split_of(self, case_id: str) -> str | None:
        rows = self.execute("select dataset_split from cases where case_id=?", (case_id,))
        return rows[0]["dataset_split"] if rows else None

    def require_case(self, case_id: str) -> None:
        split = self._split_of(case_id)
        if split is None:
            log_access("read_denied", hash_ref(case_id), False, "not_found_or_sealed", self.caller)
            raise CaseNotFound(case_id)
        if split == "HOLDOUT":
            if not config.evaluation_mode():
                log_access("read_denied", hash_ref(case_id), False, "not_found_or_sealed", self.caller)
                raise CaseNotFound(case_id)
            log_access("holdout_read", hash_ref(case_id), True, "evaluation mode", self.caller)

    def one(self, table: str, case_id: str) -> dict | None:
        self.require_case(case_id)
        rows = self.execute(f'select * from "{table}" where case_id=?', (case_id,))
        return rows[0] if rows else None

    def many(self, table: str, case_id: str, order_by: str | None = None) -> list[dict]:
        self.require_case(case_id)
        sql = f'select * from "{table}" where case_id=?'
        if order_by:
            sql += f" order by {order_by}"
        return self.execute(sql, (case_id,))

    def list_cases(self, split: str = "DEVELOPMENT", investor: str | None = None,
                   limit: int | None = None) -> list[dict]:
        if split == "HOLDOUT" and not config.evaluation_mode():
            log_access("list_denied", None, False, "sealed", self.caller)
            raise AccessDenied("requested split is not available")
        if split not in ("DEVELOPMENT", "HOLDOUT"):
            raise ValueError("split must be DEVELOPMENT or HOLDOUT")
        sql, params = "select * from cases where dataset_split=?", [split]
        if investor:
            sql += " and investor=?"
            params.append(investor)
        sql += " order by case_id"
        if limit:
            sql += f" limit {int(limit)}"
        if split == "HOLDOUT":
            log_access("holdout_list", None, True, "evaluation mode", self.caller)
        return self.execute(sql, tuple(params))
