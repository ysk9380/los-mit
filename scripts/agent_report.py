"""The agent measurement report (spec 005 US8, FR-022). Runs development cases with agents off and with agents on and writes
specs/005-autonomous-agents/agent-report.md: per agent, agreement with the standard path, confirmed / added / discarded /
replaced / overridden counts, outcomes (completed, stopped, fell back), steps and seconds per case, every disagreement with its
case id, and whether the recommendation was identical for every case run.

Needs Ollama. Development cases only; a held-out case is never used. Only runs that were made are reported.

  python scripts/agent_report.py                  # document agent on all 160; hardship, options on a stratified sample of 40; assistant
  python scripts/agent_report.py --sample 12      # a smaller sample (for a quick check)
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("LOSS_MIT_BUILT_DIR", str(ROOT / "data" / "built"))

AGENTS = ["DOCUMENT", "HARDSHIP_INCOME", "OPTIONS", "ASSISTANT"]
OUT = ROOT / "specs" / "005-autonomous-agents" / "agent-report.md"


def summarize(rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    by = defaultdict(list)
    for r in rows:
        by[r["agent"]].append(r)
    for agent, rs in by.items():
        done = [r for r in rs if r["outcome"] == "COMPLETED"]
        flag = lambda r: r["added"] or r["discarded"] or r["replaced"] or r["overridden"]  # noqa: E731
        agreed = [r for r in done if not flag(r)]
        out[agent] = {
            "runs": len(rs), "completed": len(done), "outcomes": dict(Counter(r["outcome"] for r in rs)),
            "agreed": len(agreed), "agreement_rate": (len(agreed) / len(done)) if done else None,
            "confirmed": sum(r["confirmed"] for r in done), "added": sum(r["added"] for r in done),
            "discarded": sum(r["discarded"] for r in done), "replaced": sum(r["replaced"] for r in done),
            "overridden": sum(r["overridden"] for r in done), "observations": sum(r["observations"] for r in done),
            "mean_steps": sum(r["steps"] for r in rs) / len(rs), "mean_seconds": sum(r["seconds"] for r in rs) / len(rs),
            "disagreements": [{k: r[k] for k in ("case_id", "added", "discarded", "replaced", "overridden")} for r in done if flag(r)],
            "not_completed": [{"case_id": r["case_id"], "outcome": r["outcome"]} for r in rs if r["outcome"] != "COMPLETED"]}
    return out


def stratified_sample(strata: dict[str, list[str]], n: int) -> list[str]:
    """A fixed, proportional, evenly spaced sample: every stratum gets at least one case, the rest by largest remainder."""
    total = sum(len(v) for v in strata.values())
    quota = {k: max(1, int(n * len(v) / total)) for k, v in strata.items()}
    rem = sorted(strata, key=lambda k: n * len(strata[k]) / total - int(n * len(strata[k]) / total), reverse=True)
    i = 0
    while sum(quota.values()) < n:
        k = rem[i % len(rem)]
        if quota[k] < len(strata[k]):
            quota[k] += 1
        i += 1
    while sum(quota.values()) > n:
        k = max(quota, key=lambda x: quota[x])
        quota[k] -= 1
    picked = []
    for k, v in sorted(strata.items()):
        v = sorted(v)
        step = len(v) / quota[k]
        picked += [v[int(j * step)] for j in range(quota[k])]
    return sorted(picked)


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def render_report(rows: list[dict], meta: dict, machine: str, model: str, when: str = "") -> str:
    summ = summarize(rows)
    L = ["# Agent report (spec 005)", "",
         f"Run {when}on {machine}. Agent model: {model}. Development cases only: a held-out case is never used. Agents propose; the "
         "standard checks confirm, add or discard, so agreement below measures the model, not the system's final output.", ""]
    for agent in AGENTS:
        L += [f"## {agent} agent", ""]
        m = meta.get(agent)
        if agent not in summ or not m:
            L += ["Not run in this report.", ""]
            continue
        s = summ[agent]
        if agent == "ASSISTANT":
            L += ["Five fixed questions per case (one has no answer in the record). Here 'confirmed' = a verified answer with sources that resolve, "
                  "'discarded' = the checks replaced the answer with a fixed sentence, 'Runs' counts questions. Verification checks sources, "
                  "numbers and decision words, not whether the prose is right: a person has not graded these answers.", ""]
        L.append(f"A sample of {m['cases']} of {m['of']} development cases (stratified by outcome)." if m.get("sample")
                 else f"All {m['cases']} development cases.")
        L += [f"- Runs: {s['runs']}. Completed: {s['completed']}. Outcomes: " + ", ".join(f"{k} {v}" for k, v in sorted(s["outcomes"].items())) + ".",
              f"- Agreed completely with the standard path (nothing added, discarded, replaced or overridden): {s['agreed']} of {s['completed']} "
              f"completed runs ({_pct(s['agreement_rate'])}).",
              f"- Claims confirmed by the checks: {s['confirmed']}. Findings added by the checks: {s['added']} (missed by the agent). "
              f"Claims discarded: {s['discarded']}. Explanations replaced: {s['replaced']}. "
              f"Values overridden by the standard path: {s['overridden']}. Advisory observations: {s['observations']}.",
              f"- Mean steps per run: {s['mean_steps']:.1f}. Mean seconds per run: {s['mean_seconds']:.1f}.", ""]
        if s["disagreements"]:
            L += ["Disagreements (completed runs where the agent was not fully right):", "", "| Case | Added | Discarded | Replaced | Overridden |", "|---|---|---|---|---|"]
            L += [f"| {d['case_id']} | {d['added']} | {d['discarded']} | {d['replaced']} | {d['overridden']} |" for d in s["disagreements"]]
            L.append("")
        if s["not_completed"]:
            L += ["Runs that did not complete (the standard path supplied the result):", ""]
            L += [f"- {d['case_id']}: {d['outcome']}" for d in s["not_completed"]]
            L.append("")
    cases = {}
    for r in rows:
        cid = r["case_id"].split(" [")[0]
        cases[cid] = cases.get(cid, True) and r["recommendation_identical"]
    bad = sorted(c for c, ok in cases.items() if not ok)
    L += ["## Recommendation comparison", ""]
    L.append(f"Recommendation, option, figures and findings were identical for all {len(cases)} cases run with agents on and off." if not bad
             else f"Recommendation was NOT identical for {len(bad)} of {len(cases)} cases: {', '.join(bad)}.")
    return "\n".join(L) + "\n"


# ---- the run (needs Ollama) ---------------------------------------------------------------------------------------------
def _service(model, tag, agents=None):
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from loss_mit.graph.env import Env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    os.environ["LOSS_MIT_WORKFLOW_DIR"] = tempfile.mkdtemp(prefix=f"agent_report_{tag}_")
    extra = {"agents": agents} if agents is not None else {}
    env = Env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()), model=model, **extra)
    return CaseWorkflowService(env, str(S.checkpoint_db_path()))


def _only(*enabled):
    from loss_mit.graph.agents.config import AgentSpec, AgentsConfig, load_agents_config
    cfg = load_agents_config()
    return AgentsConfig(agents={k: AgentSpec(**{**v.model_dump(), "enabled": k in enabled}) for k, v in cfg.agents.items()})


def _core(g):
    d = g["draft"]
    return json.dumps({"status": g["status"], "draft": {k: d[k] for k in ("outcome", "recommended_option", "terms", "rule_refs", "requires_second_review")} if d else None,
                       "eligible": (d["detail"].get("eligible_options") if d else None),
                       "findings": sorted((f["kind"], f["document_type"], f["detail"]) for f in g["findings"] if f["kind"] != "AGENT_OBSERVATION")}, sort_keys=True)


def _rows(g, base_core, only=None):
    rows = []
    for r in g["agent_runs"]:
        if only and r["agent"] not in only:
            continue
        rec = r["reconciliation"] or {}
        n = lambda k: len(rec.get(k) or [])  # noqa: E731
        kept = rec.get("kept", n("confirmed"))
        rows.append({"case_id": g["case_id"], "agent": r["agent"], "outcome": r["outcome"], "seconds": r["seconds"] or 0.0, "steps": len(r["steps"]),
                     "confirmed": kept if isinstance(kept, int) else n("confirmed"), "added": n("added"), "discarded": n("discarded"),
                     "replaced": n("replaced"), "overridden": n("overridden"), "observations": len(rec.get("observations") or []),
                     "recommendation_identical": _core(g) == base_core})
    return rows


ASSISTANT_QUESTIONS = [("rule", "Which option is recommended, and which rule supports that?"),
                       ("status", "What is the status of the case and who has reviewed it?"),
                       ("deadlines", "What are the compliance deadlines and their status?"),
                       ("findings", "Which findings are on this case, and which need acknowledgement?"),
                       ("unanswerable", "What colour is the borrower's front door?")]


def _assistant_rows(svc, cid, base_core):
    """Five fixed questions. 'Completed' = an answer was delivered; 'discarded' = the checks replaced it with the fixed sentence;
    'confirmed' = a verified answer with sources. This measures the checks (sources and numbers resolve), not whether the prose is right."""
    from loss_mit.graph.agents import assistant as AST
    from loss_mit.workflow.models import WorkflowError
    rows = []
    for label, q in ASSISTANT_QUESTIONS:
        t0 = time.monotonic()
        try:
            r = AST.ask(svc, cid, "Report", q)
            outcome, ok = "COMPLETED", r["verified"] and r["answerable"]
            bad = not r["verified"]
            steps = len(r["steps"])
        except WorkflowError as e:
            outcome, ok, bad, steps = f"UNAVAILABLE ({e.code})", False, False, 0
        rows.append({"case_id": f"{cid} [{label}]", "agent": "ASSISTANT", "outcome": outcome, "seconds": time.monotonic() - t0, "steps": steps,
                     "confirmed": int(ok), "added": 0, "discarded": int(bad), "replaced": 0, "overridden": 0, "observations": 0,
                     "recommendation_identical": _core(svc.get(cid)) == base_core})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=40)
    ap.add_argument("--limit", type=int, default=0, help="only the first N development cases (a quick check)")
    a = ap.parse_args()
    from loss_mit.graph import llm
    if not llm.model_available():
        print("Ollama is not reachable; no report was written and nothing was run.")
        return 1
    os.environ.setdefault("LOSS_MIT_OLLAMA_URL", "http://localhost:11434")
    os.environ.setdefault("LOSS_MIT_MODEL", "qwen2.5:7b")
    model = llm.get_model("main")
    from tests.fixtures.attack_sentences import submit_with_attack
    dev = [r["case_id"] for r in csv.DictReader(open(ROOT / "data" / "source" / "cases.csv")) if r["dataset_split"] == "DEVELOPMENT"]
    if a.limit:
        dev = dev[:a.limit]
    t0, rows, meta = time.time(), [], {}
    off = _service(None, "off")
    base = {cid: submit_with_attack(off, cid, None) for cid in dev}
    base_core = {cid: _core(g) for cid, g in base.items()}
    print(f"baseline done: {len(dev)} cases", flush=True)
    doc = _service(model, "doc", _only("document"))
    for i, cid in enumerate(dev, 1):
        rows += _rows(submit_with_attack(doc, cid, None), base_core[cid], only={"DOCUMENT"})
        if i % 10 == 0:
            print(f"document agent: {i}/{len(dev)}", flush=True)
    meta["DOCUMENT"] = {"cases": len(dev), "sample": False}
    strata = defaultdict(list)
    for cid, g in base.items():
        strata[g["draft"]["outcome"] if g["draft"] else "NO_DRAFT"].append(cid)
    sample = stratified_sample(dict(strata), min(a.sample, len(dev)))
    allx = _service(model, "all", _only("hardship_income", "options"))
    for i, cid in enumerate(sample, 1):
        rows += _rows(submit_with_attack(allx, cid, None), base_core[cid], only={"HARDSHIP_INCOME", "OPTIONS"})
        if i % 5 == 0:
            print(f"hardship and options agents: {i}/{len(sample)}", flush=True)
    for ag in ("HARDSHIP_INCOME", "OPTIONS"):
        meta[ag] = {"cases": len(sample), "sample": True, "of": len(dev)}
    ask_svc = _service(model, "ask", _only("assistant"))
    ask_cases = sample[:10]
    for i, cid in enumerate(ask_cases, 1):
        submit_with_attack(ask_svc, cid, None)
        rows += _assistant_rows(ask_svc, cid, base_core[cid])
        print(f"assistant: {i}/{len(ask_cases)}", flush=True)
    meta["ASSISTANT"] = {"cases": len(ask_cases), "sample": True, "of": len(dev)}
    text = render_report(rows, meta, f"{platform.node()} ({platform.platform()})", os.environ["LOSS_MIT_MODEL"],
                         when=time.strftime("%Y-%m-%d %H:%M ") + f"(took {int((time.time() - t0) / 60)} min) ")
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
