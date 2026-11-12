"""CaseWorkflowService: the one place that starts, resumes and validates workflow actions. The API is a thin layer
over it, and replay drives the same methods from the log. Every refusal is logged (spec 003 FR-029, FR-032)."""
from __future__ import annotations

from typing import Any

from langgraph.types import Command

from loss_mit.audit.log import AuditLog
from loss_mit.workflow.models import DecisionIn, WorkflowError
from loss_mit.workflow.store import WorkflowStore

from . import guards
from .build import build_graph, thread_id
from .env import Env, compute_digest
from .tools.case_tools import case_visible

NOT_FOUND = ("CASE_NOT_FOUND", "case not found", 404)


class CaseWorkflowService:
    def __init__(self, env: Env, checkpoint_path: str):
        self.env = env
        self.store: WorkflowStore = env.store
        self.log: AuditLog = env.log
        self.graph, self._conn = build_graph(env, checkpoint_path)

    def close(self) -> None:
        self._conn.close()

    # ---- helpers ------------------------------------------------------------------------------------------
    def _cfg(self, case_id: str, run_no: int) -> dict:
        return {"configurable": {"thread_id": thread_id(case_id, run_no)}}

    def _refuse(self, case_id: str, action: str, err: WorkflowError, payload: Any = None) -> WorkflowError:
        self.log.append(case_id, "REFUSAL", "service", action, payload, {"code": err.code, "message": err.message})
        return err

    def _run(self, case_id: str, action: str, payload: Any = None) -> dict:
        run = self.store.get_run(case_id)
        if run is None:
            raise self._refuse(case_id, action, WorkflowError(*NOT_FOUND), payload)
        return run

    def _start(self, case_id: str, run: dict) -> None:
        self._invoke(case_id, run["run_no"], {"case_id": case_id, "run_no": run["run_no"], "step": 0})

    def _invoke(self, case_id: str, run_no: int, arg) -> None:
        try:
            self.graph.invoke(arg, self._cfg(case_id, run_no))
        except Exception as e:
            self.store.update_run(case_id, status="FAILED")
            self.log.append(case_id, "STATE", "service", "failed", None, {"error": f"{type(e).__name__}: {e}"})
            raise

    # ---- actions ------------------------------------------------------------------------------------------
    def submit(self, case_id: str, plan_choices: dict | None = None, seed_from_store: bool = True,
               documents: list[dict] | None = None) -> dict:
        """Open a case. A borrower-opened case sets seed_from_store=False and passes the documents it attached, so only
        those count (spec 004). Both are written into the logged input so a replay applies them."""
        if self.env.source_log is None and not case_visible(case_id):  # unknown and held-out look identical
            self.log.append(case_id, "REFUSAL", "service", "submit", {"case_id": case_id}, {"code": "CASE_NOT_FOUND"})
            raise WorkflowError(*NOT_FOUND)
        try:
            run = self.store.create_run(case_id, plan_choices, seed_from_store)
        except WorkflowError as e:
            raise self._refuse(case_id, "submit", e)
        payload = {"case_id": case_id, "plan_choices": plan_choices or {}}
        if not seed_from_store or documents:
            payload.update({"seed_from_store": seed_from_store, "documents": documents or []})
        self.log.append(case_id, "INPUT", "service", "submit", payload)
        for d in documents or []:
            self.store.upsert_document(case_id, d, "UPLOAD")
        self._start(case_id, run)
        return self.status(case_id)

    def upload(self, case_id: str, doc: dict) -> dict:
        run = self._run(case_id, "upload", {"document_type": doc.get("document_type")})
        if run["status"] == "FINAL":
            raise self._refuse(case_id, "upload", WorkflowError("WRONG_STATE", "the case is final"),
                               {"document_type": doc.get("document_type")})
        self.log.append(case_id, "INPUT", "service", "upload", doc)
        replaced = self.store.upsert_document(case_id, doc, "UPLOAD")
        status = run["status"]
        if status == "AWAITING_DOCUMENTS":
            self._invoke(case_id, run["run_no"], Command(resume={"proceed_incomplete": False}))
        elif status in ("AWAITING_REVIEW", "AWAITING_SECOND_REVIEW"):
            self.store.set_draft_status(case_id, run["draft_version"], "STALE")
            self.store.update_run(case_id, status="NEEDS_RERUN")
        return {"document_type": doc["document_type"], "replaced": replaced, "case_status": self.status(case_id)["status"]}

    def resume(self, case_id: str, actor: str, proceed_incomplete: bool = True) -> dict:
        run = self._run(case_id, "resume", {"actor": actor})
        ok, why = guards.reviewer_name_ok(actor, self.env.settings.reserved_reviewer_names)
        if not ok:
            raise self._refuse(case_id, "resume", WorkflowError(why, "an actor name is required", 422), {"actor": actor})
        if run["status"] != "AWAITING_DOCUMENTS":
            raise self._refuse(case_id, "resume", WorkflowError("WRONG_STATE", "the case is not awaiting documents"),
                               {"status": run["status"]})
        self.log.append(case_id, "INPUT", "service", "resume", {"actor": actor, "proceed_incomplete": proceed_incomplete})
        self._invoke(case_id, run["run_no"], Command(resume={"proceed_incomplete": bool(proceed_incomplete)}))
        return self.status(case_id)

    def rerun(self, case_id: str) -> dict:
        run = self._run(case_id, "rerun")
        if run["status"] != "NEEDS_RERUN":
            raise self._refuse(case_id, "rerun", WorkflowError("WRONG_STATE", "the case does not need a re-run"),
                               {"status": run["status"]})
        self.log.append(case_id, "INPUT", "service", "rerun", {})
        n = run["run_no"] + 1
        self.store.update_run(case_id, run_no=n, round=1, status="RUNNING", step="intake")
        self._invoke(case_id, n, {"case_id": case_id, "run_no": n, "step": 0})
        return self.status(case_id)

    def decide(self, case_id: str, d: DecisionIn) -> dict:
        payload = d.model_dump()
        run = self._run(case_id, "decide", payload)

        def refuse(code, msg, http=409):
            return self._refuse(case_id, "decide", WorkflowError(code, msg, http), payload)

        ok, why = guards.reviewer_name_ok(d.reviewer, self.env.settings.reserved_reviewer_names)
        if not ok:
            raise refuse(why, "a named human reviewer is required", 422)
        if d.decision not in ("ACCEPT", "CHANGE_OPTION", "REJECT"):
            raise refuse("INVALID_DECISION", "decision must be ACCEPT, CHANGE_OPTION or REJECT", 422)
        if not (d.reason or "").strip():
            raise refuse("REASON_REQUIRED", "a reason is required", 422)
        if run["status"] == "NEEDS_RERUN":
            raise refuse("DRAFT_STALE", "the draft is out of date; re-run the case")
        want = {"AWAITING_REVIEW": "FIRST", "AWAITING_SECOND_REVIEW": "SECOND"}.get(run["status"])
        if want is None or d.stage != want:
            raise refuse("WRONG_STATE", f"the case is {run['status']}; stage {d.stage} is not open")
        draft = self.store.draft(case_id, run["draft_version"])
        if draft is None or draft["status"] != "DRAFT" or draft["input_digest"] != compute_digest(self.store, case_id):
            raise refuse("DRAFT_STALE", "the draft is out of date; re-run the case")
        findings = self.store.findings(case_id, run["run_no"])
        missing = guards.unacknowledged(findings, d.acknowledged_finding_ids)
        if missing:
            raise self._refuse(case_id, "decide", WorkflowError("FLAGS_NOT_ACKNOWLEDGED", "open flags must be "
                               "acknowledged", 422, {"finding_ids": missing}), payload)
        if d.decision == "CHANGE_OPTION" and (d.stage != "FIRST" or d.chosen_option not in
                                                (draft["payload"].get("eligible_options") or [])):
            raise refuse("OPTION_NOT_ELIGIBLE", "the chosen option was not found eligible by the rules engine", 422)
        if d.stage == "SECOND":
            first = next((x for x in self.store.decisions(case_id, run["draft_version"])
                          if x["stage"] == "FIRST" and x["round"] == run["round"]), None)
            if first and guards.norm(first["reviewer"]) == guards.norm(d.reviewer):
                raise refuse("SAME_REVIEWER", "the second reviewer must be a different person", 403)
        try:
            self.store.record_decision(case_id, run["draft_version"], run["round"], d.stage, d.reviewer.strip(),
                                       d.decision, d.chosen_option, d.reason, d.acknowledged_finding_ids)
        except WorkflowError as e:
            raise self._refuse(case_id, "decide", e, payload)
        self.store.acknowledge(case_id, run["run_no"], d.acknowledged_finding_ids, d.reviewer.strip())
        self.log.append(case_id, "REVIEWER_ACTION", "service", f"decision_{d.stage.lower()}", payload,
                        {"draft_version": run["draft_version"], "round": run["round"], "authenticated": False})
        self.log.append(case_id, "INPUT", "service", "decision", payload)
        self._invoke(case_id, run["run_no"], Command(resume={"stage": d.stage}))
        return self.status(case_id)

    # ---- reads --------------------------------------------------------------------------------------------
    def status(self, case_id: str) -> dict:
        run = self._run(case_id, "status")
        return {"case_id": case_id, "status": run["status"], "step": run["step"], "final_outcome": run["final_outcome"],
                "thread_id": thread_id(case_id, run["run_no"])}

    def get(self, case_id: str) -> dict:
        run = self._run(case_id, "get")
        v, n = run["draft_version"], run["run_no"]
        draft = self.store.draft(case_id, v) if v else None
        out = {**self.status(case_id), "run_no": n, "round": run["round"], "draft": None,
               "findings": self.store.findings(case_id, n), "deadlines": self.store.deadlines(case_id, n),
               "reviews": self.store.decisions(case_id), "assessment": self.store.assessment(case_id, n),
               "letters": [], "checker": None, "borrower_statement": None, "statement_vs_record": [],
               "agent_runs": self.store.agent_runs(case_id, n)}
        st = self.store.get_statement(case_id)
        if st:
            from .statement import statement_vs_record
            out["borrower_statement"] = st
            out["statement_vs_record"] = statement_vs_record(st["statement"], self.store.get_kv(case_id, n, "snapshot"))
        if draft:
            out["draft"] = {"version": draft["version"], "status": draft["status"], "outcome": draft["outcome"],
                            "recommended_option": draft["recommended_option"], "terms": draft["terms"],
                            "citations": draft["citations"], "rule_refs": draft["rule_refs"],
                            "requires_second_review": draft["requires_second_review"],
                            "detail": draft["payload"]}
            out["letters"] = [{"letter_type": x["letter_type"], "status": x["status"], "body": x["body"]}
                              for x in self.store.letters(case_id, v)]
            cr = self.store.checker_report(case_id, v)
            if cr:
                out["checker"] = {"verdict": cr["verdict"], "checks": cr["checks"], "model": cr["model"]}
        return out

    def check_action(self, case_id: str, action: str, actor: str) -> dict:
        """Ask whether an action may proceed. It only evaluates the compliance clock and logs the answer; it performs
        nothing. A blocked action is refused (409) and logged with the blocking deadline."""
        from .tools.clock_tools import check_blocked_actions
        run = self._run(case_id, "check_action", {"action": action})
        ok, why = guards.reviewer_name_ok(actor, self.env.settings.reserved_reviewer_names)
        if not ok:
            raise self._refuse(case_id, "check_action", WorkflowError(why, "a named actor is required", 422),
                               {"action": action})
        res = check_blocked_actions(self.store.deadlines(case_id, run["run_no"]), action)
        if not res["allowed"]:
            self.log.append(case_id, "REFUSAL", "clock", "blocked_action", {"action": action, "actor": actor}, res)
            raise WorkflowError("ACTION_BLOCKED", f"{action} is blocked by an open deadline or protection", 409, res)
        self.log.append(case_id, "STATE", "clock", "action_allowed", {"action": action, "actor": actor}, res)
        return res

    def log_entries(self, case_id: str) -> list[dict]:
        self._run(case_id, "log")
        return self.log.entries(case_id)

    def replay(self, case_id: str) -> dict:
        """Replay the case from the audit log alone and compare with what the log recorded."""
        from loss_mit.audit.log import LogIntegrityError
        from loss_mit.audit.replay import replay as _replay
        self._run(case_id, "replay")
        try:
            r = _replay(case_id, self.log)
        except LogIntegrityError as e:
            raise WorkflowError("LOG_INTEGRITY", str(e), 409, {"seq": e.seq})
        return {"matches": r["matches"], "differences": r["differences"]}
