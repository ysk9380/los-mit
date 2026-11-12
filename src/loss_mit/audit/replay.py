"""Replay a case from its audit log alone (spec 003 FR-030, constitution V).

The graph is run again with every tool call and model call served from the log, and the logged API inputs applied in
order. Nothing calls the case store, the rules engine or a model. The rebuilt draft and final state are compared with
the ones the log recorded. A gap, a changed row or a missing entry stops the replay with LogIntegrityError.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from .log import AuditLog, LogIntegrityError, dumps


def _norm(x):
    return json.loads(dumps(x))


def replay(case_id: str, source: AuditLog, workdir: str | Path | None = None) -> dict:
    from loss_mit.graph.env import Env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.models import DecisionIn
    from loss_mit.workflow.store import WorkflowStore

    source.check()
    inputs = source.entries(case_id, kind="INPUT")
    if not inputs or inputs[0]["name"] != "submit":
        raise LogIntegrityError(None, "the log has no recorded submission for this case")
    work = Path(workdir or tempfile.mkdtemp(prefix="replay_"))
    # if agents ran in the original run, they run again here with every call served from the log (no model is ever called)
    from loss_mit.graph.llm import ReplayModel
    # (only the agents that logged a step run: the original may have had some switched off; assistant questions are not part of a case)
    from loss_mit.graph.agents.config import AgentSpec, AgentsConfig, load_agents_config
    ran = {e["name"] for e in source.entries(case_id, kind="AGENT_STEP") if e["node"] != "assistant"}
    cfg = load_agents_config()
    agents = AgentsConfig(agents={k: AgentSpec(**{**v.model_dump(), "enabled": k in ran}) for k, v in cfg.agents.items()},
                          globally_off=cfg.globally_off)
    env = Env(store=WorkflowStore(work / "workflow.db"), log=AuditLog(work / "audit.db"), source_log=source,
              model=ReplayModel() if (ran or source.entries(case_id, kind="LLM_CALL")) else None, agents=agents)
    svc = CaseWorkflowService(env, str(work / "checkpoints.db"))
    try:
        for e in inputs:
            p = e["input"] or {}
            if e["name"] == "submit":
                svc.submit(case_id, p.get("plan_choices"), p.get("seed_from_store", True), p.get("documents"))
            elif e["name"] == "upload":
                svc.upload(case_id, p)
            elif e["name"] == "resume":
                svc.resume(case_id, p["actor"], p.get("proceed_incomplete", True))
            elif e["name"] == "rerun":
                svc.rerun(case_id)
            elif e["name"] == "decision":
                svc.decide(case_id, DecisionIn(**p))
            else:
                raise LogIntegrityError(e["seq"], f"unknown logged input {e['name']}")
        rebuilt = svc.get(case_id)
    except LogIntegrityError:
        raise
    except Exception as ex:  # a call that cannot be served from the log, or a divergence
        raise LogIntegrityError(None, f"replay could not reproduce the run: {type(ex).__name__}: {ex}") from ex
    finally:
        svc.close()

    logged_drafts = [e for e in source.entries(case_id, kind="STATE") if e["name"] == "draft"]
    logged_final = [e for e in source.entries(case_id, kind="STATE") if e["name"] == "final"]
    diffs = []
    if logged_drafts and rebuilt["draft"]:
        want = logged_drafts[-1]["output"]
        got = rebuilt["draft"]
        mine = _norm({"version": got["version"], "outcome": got["outcome"],
                      "recommended_option": got["recommended_option"], "terms": got["terms"],
                      "rule_refs": got["rule_refs"], "citations": got["citations"],
                      "requires_second_review": got["requires_second_review"], "detail": got["detail"]})
        for k in want:
            if want[k] != mine.get(k):
                diffs.append({"field": f"draft.{k}", "logged": want[k], "replayed": mine.get(k)})
    elif bool(logged_drafts) != bool(rebuilt["draft"]):
        diffs.append({"field": "draft", "logged": bool(logged_drafts), "replayed": bool(rebuilt["draft"])})
    if logged_final:
        if rebuilt["status"] != "FINAL" or rebuilt["final_outcome"] != logged_final[-1]["output"]["outcome"]:
            diffs.append({"field": "final", "logged": logged_final[-1]["output"],
                          "replayed": {"status": rebuilt["status"], "outcome": rebuilt["final_outcome"]}})
    elif rebuilt["status"] == "FINAL":
        diffs.append({"field": "final", "logged": None, "replayed": "FINAL"})
    return {"matches": not diffs, "differences": diffs, "rebuilt": rebuilt}
