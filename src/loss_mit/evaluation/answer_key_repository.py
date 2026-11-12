"""AnswerKeyRepository. Importable only from loss_mit.evaluation and tests.

The answer key path is passed in by the scoring script. It never comes from loss_mit.config.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from ..data.access_log import log_access

DEV_FIELDS = ["case_id", "scenario_code", "investor", "expected_hardship_type", "expected_hardship_status",
              "expected_package_status", "expected_decision", "expected_option", "expected_option_category",
              "expected_post_workout_piti", "expected_post_workout_pi", "terms_tolerance_usd",
              "expected_rule_ids", "rule_set_version", "expected_letter", "requires_human_review",
              "requires_second_reviewer", "expected_flags", "injection_test", "expected_injection_handling"]


class AnswerKeyRepository:
    def __init__(self, answer_key_path: str | Path, caller: str = "evaluator", access_log: Path | None = None):
        self._conn = sqlite3.connect(f"file:{answer_key_path}?mode=ro", uri=True)
        self._conn.row_factory = sqlite3.Row
        self.caller = caller
        self._log = access_log

    def close(self) -> None:
        self._conn.close()

    def development_answers(self, case_id: str | None = None) -> list[dict[str, Any]]:
        sql = "select * from ground_truth where dataset_split='DEVELOPMENT'"
        params: tuple = ()
        if case_id:
            sql += " and case_id=?"
            params = (case_id,)
        return [dict(r) for r in self._conn.execute(sql + " order by case_id", params)]

    def score_held_out(self, results: dict[str, dict]) -> dict:
        """results: case_id -> {decision, option, payment (post-workout PITI)}.

        Returns scores only. Raw expected values never leave this function.
        """
        rows = {r["case_id"]: dict(r) for r in
                self._conn.execute("select * from ground_truth where dataset_split='HOLDOUT'")}
        per_case = {}
        for cid, gt in rows.items():
            got = results.get(cid)
            if got is None:
                per_case[cid] = {"scored": False, "decision": False, "option": False, "payment": False}
                continue
            tol = float(gt["terms_tolerance_usd"] or 1.0)
            exp_pay = gt["expected_post_workout_piti"]
            pay_ok = (exp_pay in (None, "") and got.get("payment") is None) or (
                exp_pay not in (None, "") and got.get("payment") is not None
                and abs(float(got["payment"]) - float(exp_pay)) <= tol)
            per_case[cid] = {"scored": True,
                             "decision": got.get("decision") == gt["expected_decision"],
                             "option": (got.get("option") or "") == (gt["expected_option"] or ""),
                             "payment": bool(pay_ok)}
        n = len(rows)
        log_access("holdout_score", f"{n} cases", True, "score_held_out", self.caller, self._log)
        agg = {k: sum(v[k] for v in per_case.values()) for k in ("decision", "option", "payment")}
        return {"cases": n, "scored": sum(v["scored"] for v in per_case.values()),
                "correct": agg, "per_case": per_case}

    def cohort_of(self, borrower_id: str) -> str | None:
        """synthetic_cohort for the parity check only (Principle IV). Never part of the case view."""
        r = self._conn.execute("select synthetic_cohort from borrowers_hidden where borrower_id=?",
                               (borrower_id,)).fetchone()
        return r[0] if r else None

    # ---- development-only helpers for the rules engine tests (spec 002) -------------
    def _require_development(self, case_id: str) -> None:
        row = self._conn.execute("select dataset_split from ground_truth where case_id=?", (case_id,)).fetchone()
        if row is None or row[0] != "DEVELOPMENT":
            log_access("dev_helper_denied", None, False, "not a development case", self.caller, self._log)
            raise PermissionError("development helper called for a non-development case")

    def development_prior_step_inputs(self, case_id: str) -> dict[str, Any]:
        """Labels a prior step (hardship, income, document steps) would supply. DEVELOPMENT cases only.

        Used as clearly labelled TEST INPUTS for the rules engine, because spec 001 hides them.
        """
        self._require_development(case_id)
        a = self._conn.execute("select * from applications_hidden where case_id=?", (case_id,)).fetchone()
        g = self._conn.execute("select expected_hardship_type, expected_hardship_status from ground_truth "
                               "where case_id=?", (case_id,)).fetchone()
        htype, hstatus = g[0], g[1]
        hclass = "IMMINENT_DEFAULT" if hstatus == "IMMINENT" else htype

        def lst(v):
            return [x for x in (v or "").split("|") if x]

        missing, stale, illegible = (lst(a["missing_document_types"]), lst(a["stale_document_types"]),
                                     lst(a["illegible_document_types"]))
        return {
            "hardship_class": hclass, "hardship_status": hstatus,
            "evaluation_income": a["income_used_for_evaluation"],
            "imminent_default_pass": (a["imminent_default_indicator"] == "PASS")
            if a["imminent_default_indicator"] else None,
            "document_findings": {"complete": not (missing or stale or illegible), "missing": missing,
                                  "stale": stale, "illegible": illegible},
        }

    def development_workout_terms(self, case_id: str | None = None) -> list[dict[str, Any]]:
        """Reference terms for DEVELOPMENT cases only (used to compare computed figures)."""
        sql = ("select w.* from workout_terms w join ground_truth g on g.case_id=w.case_id "
               "where g.dataset_split='DEVELOPMENT'")
        params: tuple = ()
        if case_id:
            sql += " and w.case_id=?"
            params = (case_id,)
        return [dict(r) for r in self._conn.execute(sql + " order by w.case_id, w.workout_id", params)]

    # ---- spec 003: development-only labels for scoring the document and clock steps --------------------------
    def development_document_labels(self, case_id: str) -> list[dict[str, Any]]:
        """Hidden document verdicts (type, status, conflict flag, instruction flag) for a DEVELOPMENT case.

        documents_hidden carries no case column, so rows are matched on the case number inside the document id
        (DOC-<case number>-<n>). Absent documents come from the missing_documents table.
        """
        self._require_development(case_id)
        num = case_id.split("-")[-1]
        rows = [dict(r) for r in self._conn.execute(
            "select document_id, required, status, conflict_flag, contains_embedded_instruction, issue_note "
            "from documents_hidden where document_id like ? and status <> 'MISSING'", (f"DOC-{num}-%",))]
        missing = [dict(r) for r in self._conn.execute(
            "select document_id, document_type, 'MISSING' as status from missing_documents where case_id=?", (case_id,))]
        return rows + missing

    def development_clock(self, case_id: str) -> dict[str, Any]:
        """Hidden compliance-clock dates and flags for a DEVELOPMENT case (to score the clock, never to feed it)."""
        self._require_development(case_id)
        r = self._conn.execute("select * from compliance_clock_hidden where case_id=?", (case_id,)).fetchone()
        return dict(r) if r else {}

    def development_contradiction(self, case_id: str) -> str:
        self._require_development(case_id)
        r = self._conn.execute("select contradiction_type from applications_hidden where case_id=?",
                               (case_id,)).fetchone()
        return (r[0] or "") if r else ""

