"""The agent report (specs 005 US8 and 006). Runs development cases through the agents with a real model and writes
specs/005-autonomous-agents/agent-report.md: per agent, how many attempts completed, why the others stopped the case, how
many claims the tool results supported and how many were rejected, and steps and seconds per attempt.

Since spec 006 there is no plain-code baseline, so there is nothing to agree with: this report measures whether the agents
finish, not whether they are right. Whether the answer is right is checked by the rules tests against the answer key.

Needs Ollama. Development cases only; a held-out case is never used. Only runs that were made are reported.

  python scripts/agent_report.py                 # an evenly spaced sample of 40 development cases, then the assistant on 10
  python scripts/agent_report.py --sample 12     # a smaller sample (for a quick check)
  python scripts/agent_report.py --limit 4       # only the first 4 development cases (a quick check)
"""
from __future__ import annotations

import argparse
import csv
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
        out[agent] = {
            "runs": len(rs), "completed": len(done), "completion_rate": len(done) / len(rs),
            "outcomes": dict(Counter(r["outcome"] for r in rs)),
            "accepted": sum(r["accepted"] for r in rs), "rejected": sum(r["rejected"] for r in rs),
            "observations": sum(r["observations"] for r in rs),
            "mean_steps": sum(r["steps"] for r in rs) / len(rs), "mean_seconds": sum(r["seconds"] for r in rs) / len(rs),
            "stopped": [{"case_id": r["case_id"], "outcome": r["outcome"]} for r in rs if r["outcome"] != "COMPLETED"]}
    return out


def evenly_spaced(ids: list[str], n: int) -> list[str]:
    """A fixed sample: every k-th case of the sorted list."""
    ids = sorted(ids)
    if n >= len(ids):
        return ids
    step = len(ids) / n
    return [ids[int(i * step)] for i in range(n)]


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def render_report(rows: list[dict], meta: dict, machine: str, model: str, when: str = "") -> str:
    summ = summarize(rows)
    L = ["# Agent report (specs 005 and 006)", "",
         f"Run {when}on {machine}. Agent model: {model}. Development cases only: a held-out case is never used. The agents are the only "
         "path (there is no plain-code baseline), so this report measures whether they finish and how many of their claims the tool "
         "results supported. It does not measure whether an answer is right; the rules are checked against the answer key elsewhere.", ""]
    for agent in AGENTS:
        L += [f"## {agent} agent", ""]
        m = meta.get(agent)
        if agent not in summ or not m:
            L += ["Not run in this report.", ""]
            continue
        s = summ[agent]
        if agent == "ASSISTANT":
            L += ["Five fixed questions per case (one has no answer in the record). Here 'accepted' = a verified answer with sources that resolve, "
                  "'rejected' = the checks replaced the answer with a fixed sentence, 'Runs' counts questions. Verification checks sources, "
                  "numbers and decision words, not whether the prose is right: a person has not graded these answers.", ""]
        L.append(f"A sample of {m['cases']} of {m['of']} development cases." if m.get("sample") else f"All {m['cases']} development cases.")
        L += [f"- Attempts: {s['runs']}. Completed: {s['completed']} ({_pct(s['completion_rate'])}). Outcomes: "
              + ", ".join(f"{k} {v}" for k, v in sorted(s["outcomes"].items())) + ".",
              f"- Claims accepted (supported by the tool results): {s['accepted']}. Answers rejected as unsupported: {s['rejected']}. "
              f"Advisory observations: {s['observations']}.",
              f"- Mean steps per attempt: {s['mean_steps']:.1f}. Mean seconds per attempt: {s['mean_seconds']:.1f}.", ""]
        if s["stopped"]:
            L += ["Attempts that did not complete (the case stopped and waits for a re-run):", ""]
            L += [f"- {d['case_id']}: {d['outcome']}" for d in s["stopped"]]
            L.append("")
    return "\n".join(L) + "\n"


# ---- the run (needs Ollama) ---------------------------------------------------------------------------------------------
def _service(model, tag):
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    from tests.fixtures.agents_env import make_env
    os.environ["LOSS_MIT_WORKFLOW_DIR"] = tempfile.mkdtemp(prefix=f"agent_report_{tag}_")
    env = make_env(WorkflowStore(S.workflow_db_path()), AuditLog(S.audit_db_path()), model=model)      # real model, in-process tool server
    return CaseWorkflowService(env, str(S.checkpoint_db_path()))


def _rows(g):
    rows = []
    for r in g["agent_runs"]:
        rec = r["reconciliation"] or {}
        rows.append({"case_id": g["case_id"], "agent": r["agent"], "outcome": r["outcome"], "seconds": r["seconds"] or 0.0, "steps": len(r["steps"]),
                     "accepted": len(rec.get("accepted") or []), "rejected": len(rec.get("rejected") or []),
                     "observations": sum(1 for a in rec.get("accepted") or [] if a.get("category") == "observation")})
    return rows


ASSISTANT_QUESTIONS = [("rule", "Which option is recommended, and which rule supports that?"),
                       ("status", "What is the status of the case and who has reviewed it?"),
                       ("deadlines", "What are the compliance deadlines and their status?"),
                       ("findings", "Which findings are on this case, and which need acknowledgement?"),
                       ("unanswerable", "What colour is the borrower's front door?")]


def _assistant_rows(svc, cid):
    """Five fixed questions. 'Completed' = an answer was delivered; 'rejected' = the checks replaced it with the fixed sentence;
    'accepted' = a verified answer with sources. This measures the checks (sources and numbers resolve), not whether the prose is right."""
    from loss_mit.graph.agents import assistant as AST
    from loss_mit.workflow.models import WorkflowError
    rows = []
    for label, q in ASSISTANT_QUESTIONS:
        t0 = time.monotonic()
        try:
            r = AST.ask(svc, cid, "Report", q)
            outcome, ok, bad, steps = "COMPLETED", r["verified"] and r["answerable"], not r["verified"], len(r["steps"])
        except WorkflowError as e:
            outcome, ok, bad, steps = f"UNAVAILABLE ({e.code})", False, False, 0
        rows.append({"case_id": f"{cid} [{label}]", "agent": "ASSISTANT", "outcome": outcome, "seconds": time.monotonic() - t0, "steps": steps,
                     "accepted": int(ok), "rejected": int(bad), "observations": 0})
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
    sample = evenly_spaced(dev, min(a.sample, len(dev)))
    t0, rows, meta = time.time(), [], {}
    svc = _service(model, "all")
    for i, cid in enumerate(sample, 1):
        rows += _rows(submit_with_attack(svc, cid, None))
        if i % 5 == 0:
            print(f"agents: {i}/{len(sample)}", flush=True)
    for ag in ("DOCUMENT", "HARDSHIP_INCOME", "OPTIONS"):
        meta[ag] = {"cases": len(sample), "sample": len(sample) < len(dev), "of": len(dev)}
    ask_cases = [c for c in sample if svc.get(c)["draft"]][:10]
    for i, cid in enumerate(ask_cases, 1):
        rows += _assistant_rows(svc, cid)
        print(f"assistant: {i}/{len(ask_cases)}", flush=True)
    meta["ASSISTANT"] = {"cases": len(ask_cases), "sample": True, "of": len(dev)}
    text = render_report(rows, meta, f"{platform.node()} ({platform.platform()})", os.environ["LOSS_MIT_MODEL"],
                         when=time.strftime("%Y-%m-%d %H:%M ") + f"(took {int((time.time() - t0) / 60)} min) ")
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
