"""workflow.db: this feature's own state (data-model.md). Spec 001's inputs database is never written.

Safety is enforced here as well as in the graph: a case_run cannot be set to FINAL unless the reviewer decisions
that the rules require are stored (triggers below).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loss_mit.audit.log import dumps

from .models import (AGENT_OUTCOMES, DECISIONS, FINDING_KINDS, OUTCOMES, RUN_STATUSES, STAGES, STOP_REASONS, STOP_STEPS,
                     WorkflowError)


def _q(vals) -> str:
    return ",".join(f"'{v}'" for v in vals)


_FINAL_CHECK = """
select raise(abort, 'FINAL refused: no recorded first reviewer decision')
 where NEW.status='FINAL' and not exists (select 1 from reviewer_decision d where d.case_id=NEW.case_id
   and d.draft_version=NEW.draft_version and d.round=NEW.round and d.stage='FIRST');
select raise(abort, 'FINAL refused: draft is not current')
 where NEW.status='FINAL' and exists (select 1 from draft_recommendation r where r.case_id=NEW.case_id
   and r.version=NEW.draft_version and r.status in ('STALE','SUPERSEDED'));
select raise(abort, 'FINAL refused: a denial needs a second reviewer who is a different person')
 where NEW.status='FINAL' and (
   exists (select 1 from draft_recommendation r where r.case_id=NEW.case_id and r.version=NEW.draft_version
           and r.outcome='NO_RETENTION_OPTION')
   or exists (select 1 from reviewer_decision f where f.case_id=NEW.case_id and f.draft_version=NEW.draft_version
           and f.round=NEW.round and f.stage='FIRST' and f.decision='REJECT'))
 and not exists (select 1 from reviewer_decision s join reviewer_decision f
     on f.case_id=s.case_id and f.draft_version=s.draft_version and f.round=s.round and f.stage='FIRST'
   where s.case_id=NEW.case_id and s.draft_version=NEW.draft_version and s.round=NEW.round and s.stage='SECOND'
     and s.decision='ACCEPT' and lower(trim(s.reviewer)) <> lower(trim(f.reviewer)));
"""

SCHEMA = f"""
create table if not exists case_run (
  case_id text primary key,
  status text not null check (status in ({_q(RUN_STATUSES)})),
  step text, run_no integer not null default 1, round integer not null default 1,
  draft_version integer not null default 0, input_digest text, plan_choices_json text, final_outcome text,
  seed_from_store integer not null default 1,
  stopped_agent text check (stopped_agent is null or stopped_agent in ('DOCUMENT','HARDSHIP_INCOME','OPTIONS')),
  stop_reason text check (stop_reason is null or stop_reason in ({_q(STOP_REASONS)})),
  stopped_step text check (stopped_step is null or stopped_step in ({_q(STOP_STEPS)})), stopped_at text,
  created_at text not null, updated_at text not null);
create table if not exists uploaded_document (
  case_id text not null, document_type text not null, document_date text, received_date text, page_count real,
  ocr_confidence real, extracted_fields_json text, embedded_text_sample text,
  source text not null check (source in ('STORE','UPLOAD')), uploaded_at text not null,
  primary key (case_id, document_type));
create table if not exists extracted_fact (
  case_id text not null, run_no integer not null, document_type text not null, field text not null, value text,
  page_citation text, legible integer not null);
create table if not exists finding (
  id text not null, case_id text not null, run_no integer not null,
  kind text not null check (kind in ({_q(FINDING_KINDS)})), severity text, document_type text, page_citation text,
  detail text, quoted_text text, requires_ack integer not null default 0, acknowledged_by text, acknowledged_at text,
  source text not null default 'CHECKS' check (source in ('CHECKS','AGENT','BOTH')),
  primary key (case_id, run_no, id));
create table if not exists assessment (case_id text not null, run_no integer not null, payload_json text not null,
  primary key (case_id, run_no));
create table if not exists draft_recommendation (
  case_id text not null, version integer not null,
  status text not null check (status in ('DRAFT','STALE','ACCEPTED','SUPERSEDED')),
  outcome text not null check (outcome in ({_q(OUTCOMES)})), recommended_option text, terms_json text not null,
  rule_refs_json text, citations_json text, input_digest text, requires_second_review integer not null,
  payload_json text not null, checker_report_id integer, created_at text not null,
  primary key (case_id, version));
create table if not exists draft_letter (
  id integer primary key autoincrement, case_id text not null, draft_version integer not null,
  letter_type text not null, body text not null, figures_json text not null,
  status text not null check (status = 'DRAFT'));
create table if not exists deadline (
  case_id text not null, run_no integer not null, name text not null, source_rule_id text, derived_from text,
  due_date text, status text not null, blocks_json text);
create table if not exists checker_report (
  id integer primary key autoincrement, case_id text not null, draft_version integer not null, model text,
  verdict text not null check (verdict in ('AGREES','DISPUTES')), checks_json text not null,
  input_manifest_json text not null);
create table if not exists reviewer_decision (
  id integer primary key autoincrement, case_id text not null, draft_version integer not null,
  round integer not null default 1, stage text not null check (stage in ({_q(STAGES)})),
  reviewer text not null check (length(trim(reviewer)) > 0),
  decision text not null check (decision in ({_q(DECISIONS)})), chosen_option text,
  reason text not null check (length(trim(reason)) > 0), acknowledged_json text, created_at text not null,
  unique (case_id, draft_version, round, stage));
create table if not exists agent_run (
  id integer primary key autoincrement, case_id text not null, run_no integer not null,
  agent text not null check (agent in ('DOCUMENT','HARDSHIP_INCOME','OPTIONS')), model text,
  attempt integer not null default 1,
  outcome text not null check (outcome in ({_q(AGENT_OUTCOMES)}) or outcome = 'DISABLED'),
  steps_json text not null, answer_json text, reconciliation_json text, seconds real, started_at text, ended_at text,
  unique (case_id, run_no, agent, attempt));
create table if not exists assistant_exchange (
  id integer primary key autoincrement, case_id text not null, run_no integer not null, reviewer text not null,
  question text not null, answerable integer not null, answer text not null, citations_json text not null,
  steps_json text not null, verified integer not null, asked_at text not null);
create table if not exists kv (case_id text not null, run_no integer not null, key text not null,
  value_json text not null, primary key (case_id, run_no, key));
create table if not exists borrower_statement (case_id text primary key, statement_json text not null,
  submitted_at text not null);
create trigger if not exists case_run_final_ins before insert on case_run begin {_FINAL_CHECK} end;
create trigger if not exists case_run_final_upd before update on case_run begin {_FINAL_CHECK} end;
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class WorkflowStore:
    def __init__(self, path: str | Path, readonly: bool = False):
        """`readonly=True` opens the file read-only (SQLite mode=ro): the MCP tool server uses it, so it has no way to write."""
        self.path = str(path)
        self.readonly = readonly
        self._lock = threading.RLock()
        if readonly:
            self._c = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, check_same_thread=False, isolation_level=None, timeout=5)
            self._c.row_factory = sqlite3.Row
            return
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._c = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._c.row_factory = sqlite3.Row
        self._c.executescript(SCHEMA)

    def close(self) -> None:
        self._c.close()

    # generic ---------------------------------------------------------------------------------------------------
    def _x(self, sql: str, p: tuple = ()):
        with self._lock:
            return self._c.execute(sql, p)

    def _one(self, sql: str, p: tuple = ()) -> dict | None:
        r = self._x(sql, p).fetchone()
        return dict(r) if r else None

    def _all(self, sql: str, p: tuple = ()) -> list[dict]:
        return [dict(r) for r in self._x(sql, p).fetchall()]

    # case_run --------------------------------------------------------------------------------------------------
    def create_run(self, case_id: str, plan_choices: dict | None, seed_from_store: bool = True) -> dict:
        t = now()
        try:
            self._x("insert into case_run(case_id,status,step,run_no,created_at,updated_at,plan_choices_json,"
                    "seed_from_store) values (?,?,?,?,?,?,?,?)",
                    (case_id, "RUNNING", "intake", 1, t, t, dumps(plan_choices or {}), int(seed_from_store)))
        except sqlite3.IntegrityError as e:
            raise WorkflowError("RUN_EXISTS", f"a run already exists for {case_id}") from e
        return self.get_run(case_id)

    def list_runs(self) -> list[dict]:
        """Every run, in the order they were opened (the case list sorts them)."""
        rows = self._all("select rowid as _row, * from case_run order by rowid")
        for r in rows:
            r["plan_choices"] = json.loads(r["plan_choices_json"] or "{}")
        return rows

    def get_run(self, case_id: str) -> dict | None:
        r = self._one("select * from case_run where case_id=?", (case_id,))
        if r:
            r["plan_choices"] = json.loads(r["plan_choices_json"] or "{}")
        return r

    def update_run(self, case_id: str, **fields) -> None:
        fields["updated_at"] = now()
        try:
            self._x(f"update case_run set {', '.join(f'{k}=?' for k in fields)} where case_id=?",
                    (*fields.values(), case_id))
        except sqlite3.DatabaseError as e:
            raise WorkflowError("FINAL_REFUSED", str(e), 409) from e

    # documents -------------------------------------------------------------------------------------------------
    def upsert_document(self, case_id: str, d: dict, source: str) -> bool:
        """Returns True if it replaced an earlier row of the same type."""
        with self._lock:
            had = self._one("select 1 as x from uploaded_document where case_id=? and document_type=?",
                            (case_id, d["document_type"])) is not None
            self._x("insert or replace into uploaded_document values (?,?,?,?,?,?,?,?,?,?)",
                    (case_id, d["document_type"], d.get("document_date"), d.get("received_date"),
                     d.get("page_count"), d.get("ocr_confidence"),
                     dumps(d.get("extracted_fields")) if d.get("extracted_fields") is not None else None,
                     d.get("embedded_text_sample"), source, now()))
            return had

    def documents(self, case_id: str) -> list[dict]:
        rows = self._all("select * from uploaded_document where case_id=? order by document_type", (case_id,))
        for r in rows:
            r["extracted_fields"] = json.loads(r["extracted_fields_json"]) if r["extracted_fields_json"] else None
        return rows

    # facts, findings -------------------------------------------------------------------------------------------
    def replace_facts(self, case_id: str, run_no: int, facts: list[dict]) -> None:
        with self._lock:
            self._x("delete from extracted_fact where case_id=? and run_no=?", (case_id, run_no))
            for f in facts:
                self._x("insert into extracted_fact values (?,?,?,?,?,?,?)",
                        (case_id, run_no, f["document_type"], f["field"], dumps(f["value"]), f.get("page_citation"),
                         int(f.get("legible", True))))

    def facts(self, case_id: str, run_no: int) -> list[dict]:
        rows = self._all("select * from extracted_fact where case_id=? and run_no=?", (case_id, run_no))
        for r in rows:
            r["value"] = json.loads(r["value"]) if r["value"] is not None else None
            r["legible"] = bool(r["legible"])
        return rows

    def replace_findings(self, case_id: str, run_no: int, findings: list[dict], keep_acks: bool = True) -> list[dict]:
        with self._lock:
            old = {(f["kind"], f["document_type"], f["detail"]): f for f in self.findings(case_id, run_no)}
            self._x("delete from finding where case_id=? and run_no=?", (case_id, run_no))
            out = []
            for i, f in enumerate(findings, 1):
                fid = f"F-{i}"
                prev = old.get((f["kind"], f.get("document_type"), f["detail"])) if keep_acks else None
                self._x("insert into finding(id,case_id,run_no,kind,severity,document_type,page_citation,detail,quoted_text,"
                        "requires_ack,acknowledged_by,acknowledged_at,source) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (fid, case_id, run_no, f["kind"], f.get("severity", "INFO"), f.get("document_type"),
                         f.get("page_citation"), f["detail"], f.get("quoted_text"), int(f.get("requires_ack", False)),
                         prev["acknowledged_by"] if prev else None, prev["acknowledged_at"] if prev else None,
                         f.get("source", "CHECKS")))
                out.append({**f, "id": fid})
            return out

    def add_findings(self, case_id: str, run_no: int, findings: list[dict]) -> list[dict]:
        with self._lock:
            cur = self.findings(case_id, run_no)
            n = max([int(f["id"][2:]) for f in cur] + [0])
            out = []
            for f in findings:
                n += 1
                fid = f"F-{n}"
                self._x("insert into finding(id,case_id,run_no,kind,severity,document_type,page_citation,detail,quoted_text,"
                        "requires_ack,acknowledged_by,acknowledged_at,source) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (fid, case_id, run_no, f["kind"], f.get("severity", "INFO"), f.get("document_type"),
                         f.get("page_citation"), f["detail"], f.get("quoted_text"), int(f.get("requires_ack", False)),
                         None, None, f.get("source", "CHECKS")))
                out.append({**f, "id": fid})
            return out

    def put_statement(self, case_id: str, statement: dict) -> None:
        self._x("insert or replace into borrower_statement values (?,?,?)", (case_id, dumps(statement), now()))

    def get_statement(self, case_id: str) -> dict | None:
        r = self._one("select * from borrower_statement where case_id=?", (case_id,))
        return {"statement": json.loads(r["statement_json"]), "submitted_at": r["submitted_at"]} if r else None

    def next_attempt(self, case_id: str, run_no: int, agent: str) -> int:
        r = self._one("select max(attempt) as m from agent_run where case_id=? and run_no=? and agent=?", (case_id, run_no, agent))
        return int(r["m"] or 0) + 1

    def put_agent_run(self, case_id: str, run_no: int, agent: str, model: str, outcome: str, steps: list,
                      answer: dict | None, reconciliation: dict | None, seconds: float) -> int:
        """Adds one attempt. An earlier attempt of the same agent is never overwritten (spec 006)."""
        t = now()
        with self._lock:
            attempt = self.next_attempt(case_id, run_no, agent)
            cur = self._x("insert into agent_run(case_id,run_no,agent,model,attempt,outcome,steps_json,answer_json,reconciliation_json,"
                          "seconds,started_at,ended_at) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                          (case_id, run_no, agent, model, attempt, outcome, dumps(steps), dumps(answer) if answer is not None else None,
                           dumps(reconciliation) if reconciliation is not None else None, seconds, t, t))
        return int(cur.lastrowid)

    def set_stopped(self, case_id: str, agent: str, reason: str, step: str) -> None:
        self.update_run(case_id, status="AGENT_STOPPED", stopped_agent=agent, stop_reason=reason, stopped_step=step, stopped_at=now())

    def clear_stopped(self, case_id: str) -> None:
        self.update_run(case_id, stopped_agent=None, stop_reason=None, stopped_step=None, stopped_at=None)

    def agent_runs(self, case_id: str, run_no: int) -> list[dict]:
        rows = self._all("select * from agent_run where case_id=? and run_no=? order by id", (case_id, run_no))
        for r in rows:
            r["steps"] = json.loads(r.pop("steps_json"))
            a = r.pop("answer_json")
            r["answer"] = json.loads(a) if a is not None else None
            rc = r.pop("reconciliation_json")
            r["reconciliation"] = json.loads(rc) if rc is not None else None
        return rows

    def put_exchange(self, case_id: str, run_no: int, reviewer: str, question: str, answerable: bool, answer: str,
                     citations: list, steps: list, verified: bool) -> int:
        cur = self._x("insert into assistant_exchange(case_id,run_no,reviewer,question,answerable,answer,citations_json,"
                      "steps_json,verified,asked_at) values (?,?,?,?,?,?,?,?,?,?)",
                      (case_id, run_no, reviewer, question, int(answerable), answer, dumps(citations), dumps(steps),
                       int(verified), now()))
        return int(cur.lastrowid)

    def exchanges(self, case_id: str) -> list[dict]:
        rows = self._all("select * from assistant_exchange where case_id=? order by id", (case_id,))
        for r in rows:
            r["citations"] = json.loads(r.pop("citations_json"))
            r["steps"] = json.loads(r.pop("steps_json"))
            r["answerable"], r["verified"] = bool(r["answerable"]), bool(r["verified"])
        return rows

    def put_kv(self, case_id: str, run_no: int, key: str, value: Any) -> None:
        self._x("insert or replace into kv values (?,?,?,?)", (case_id, run_no, key, dumps(value)))

    def get_kv(self, case_id: str, run_no: int, key: str) -> Any:
        r = self._one("select value_json from kv where case_id=? and run_no=? and key=?", (case_id, run_no, key))
        return json.loads(r["value_json"]) if r else None

    def findings(self, case_id: str, run_no: int | None = None) -> list[dict]:
        if run_no is None:
            r = self.get_run(case_id)
            run_no = r["run_no"] if r else 1
        rows = self._all("select * from finding where case_id=? and run_no=? order by requires_ack desc, "
                         "cast(substr(id,3) as integer)", (case_id, run_no))
        for r in rows:
            r["requires_ack"] = bool(r["requires_ack"])
        return rows

    def acknowledge(self, case_id: str, run_no: int, ids: list[str], reviewer: str) -> None:
        for i in ids:
            self._x("update finding set acknowledged_by=?, acknowledged_at=? where case_id=? and run_no=? and id=?",
                    (reviewer, now(), case_id, run_no, i))

    # assessment ------------------------------------------------------------------------------------------------
    def save_assessment(self, case_id: str, run_no: int, payload: dict) -> None:
        self._x("insert or replace into assessment values (?,?,?)", (case_id, run_no, dumps(payload)))

    def assessment(self, case_id: str, run_no: int) -> dict | None:
        r = self._one("select payload_json from assessment where case_id=? and run_no=?", (case_id, run_no))
        return json.loads(r["payload_json"]) if r else None

    # drafts ----------------------------------------------------------------------------------------------------
    def save_draft(self, case_id: str, version: int, outcome: str, recommended_option: str | None, terms: list[dict],
                   rule_refs: list, citations: list, input_digest: str, requires_second_review: bool,
                   payload: dict) -> None:
        for t in terms:
            if not t.get("rule_id") or not t.get("rule_set_version"):
                raise ValueError(f"term {t.get('name')} has no rule_id and rule_set_version; refusing to save")
        with self._lock:
            self._x("update draft_recommendation set status='SUPERSEDED' where case_id=? and status in "
                    "('DRAFT','STALE') and version<>?", (case_id, version))
            self._x("insert or replace into draft_recommendation values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (case_id, version, "DRAFT", outcome, recommended_option, dumps(terms), dumps(rule_refs),
                     dumps(citations), input_digest, int(requires_second_review), dumps(payload), None, now()))

    def draft(self, case_id: str, version: int | None = None) -> dict | None:
        sql = "select * from draft_recommendation where case_id=?"
        p: tuple = (case_id,)
        if version is not None:
            sql += " and version=?"
            p += (version,)
        r = self._one(sql + " order by version desc limit 1", p)
        if not r:
            return None
        r["terms"] = json.loads(r["terms_json"])
        r["rule_refs"] = json.loads(r["rule_refs_json"] or "[]")
        r["citations"] = json.loads(r["citations_json"] or "[]")
        r["payload"] = json.loads(r["payload_json"])
        r["requires_second_review"] = bool(r["requires_second_review"])
        return r

    def set_draft_status(self, case_id: str, version: int, status: str) -> None:
        self._x("update draft_recommendation set status=? where case_id=? and version=?", (status, case_id, version))

    def update_draft_payload(self, case_id: str, version: int, payload: dict, checker_report_id: int | None = None):
        self._x("update draft_recommendation set payload_json=?, checker_report_id=coalesce(?,checker_report_id) "
                "where case_id=? and version=?", (dumps(payload), checker_report_id, case_id, version))

    # letters ---------------------------------------------------------------------------------------------------
    def save_letter(self, case_id: str, draft_version: int, letter_type: str, body: str, figures: dict) -> None:
        d = self.draft(case_id, draft_version)
        if d is None:
            raise ValueError("no draft for this letter")
        by_name = {t["name"]: str(t["value"]) for t in d["terms"]}
        for name, val in figures.items():
            if name not in by_name or by_name[name] != str(val):
                raise ValueError(f"letter figure {name}={val} does not equal the draft's terms figure")
        self._x("insert into draft_letter(case_id,draft_version,letter_type,body,figures_json,status)"
                " values (?,?,?,?,?, 'DRAFT')", (case_id, draft_version, letter_type, body, dumps(figures)))

    def letters(self, case_id: str, draft_version: int | None = None) -> list[dict]:
        if draft_version is None:
            d = self.draft(case_id)
            draft_version = d["version"] if d else 0
        return self._all("select * from draft_letter where case_id=? and draft_version=? order by id",
                         (case_id, draft_version))

    # deadlines, checker ----------------------------------------------------------------------------------------
    def replace_deadlines(self, case_id: str, run_no: int, rows: list[dict]) -> None:
        with self._lock:
            self._x("delete from deadline where case_id=? and run_no=?", (case_id, run_no))
            for r in rows:
                self._x("insert into deadline values (?,?,?,?,?,?,?,?)",
                        (case_id, run_no, r["name"], r.get("source_rule_id"), r.get("derived_from"), r.get("due_date"),
                         r["status"], dumps(r.get("blocks", []))))

    def deadlines(self, case_id: str, run_no: int) -> list[dict]:
        rows = self._all("select * from deadline where case_id=? and run_no=? order by rowid", (case_id, run_no))
        for r in rows:
            r["blocks"] = json.loads(r.pop("blocks_json") or "[]")
        return rows

    def save_checker_report(self, case_id: str, draft_version: int, model: str, verdict: str, checks: list,
                            manifest: dict) -> int:
        cur = self._x("insert into checker_report(case_id,draft_version,model,verdict,checks_json,"
                      "input_manifest_json) values (?,?,?,?,?,?)",
                      (case_id, draft_version, model, verdict, dumps(checks), dumps(manifest)))
        return int(cur.lastrowid)

    def checker_report(self, case_id: str, draft_version: int) -> dict | None:
        r = self._one("select * from checker_report where case_id=? and draft_version=? order by id desc limit 1",
                      (case_id, draft_version))
        if r:
            r["checks"] = json.loads(r["checks_json"])
            r["input_manifest"] = json.loads(r["input_manifest_json"])
        return r

    # decisions -------------------------------------------------------------------------------------------------
    def record_decision(self, case_id: str, draft_version: int, round_: int, stage: str, reviewer: str,
                        decision: str, chosen_option: str | None, reason: str, acknowledged: list[str]) -> int:
        try:
            cur = self._x("insert into reviewer_decision(case_id,draft_version,round,stage,reviewer,decision,"
                          "chosen_option,reason,acknowledged_json,created_at) values (?,?,?,?,?,?,?,?,?,?)",
                          (case_id, draft_version, round_, stage, reviewer, decision, chosen_option, reason,
                           dumps(acknowledged), now()))
        except sqlite3.IntegrityError as e:
            if "UNIQUE" in str(e):
                raise WorkflowError("STATE_CHANGED", "another reviewer action was recorded first") from e
            raise WorkflowError("INVALID_DECISION", str(e), 422) from e
        return int(cur.lastrowid)

    def decisions(self, case_id: str, draft_version: int | None = None) -> list[dict]:
        sql, p = "select * from reviewer_decision where case_id=?", (case_id,)
        if draft_version is not None:
            sql += " and draft_version=?"
            p += (draft_version,)
        rows = self._all(sql + " order by id", p)
        for r in rows:
            r["acknowledged_finding_ids"] = json.loads(r["acknowledged_json"] or "[]")
        return rows
