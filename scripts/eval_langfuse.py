"""Evaluation workbench runner (spec 007; contracts/eval-cli.md; constitution v1.3.0).

Loads a fixed sample of DEVELOPMENT cases (config/evaluation.yaml) into the local Langfuse as a dataset, runs them through
the real workflow under a unique label, and records deterministic per-case scores against the answer key. Held-out cases
never reach Langfuse: this script refuses to run in evaluation mode, and the dataset is built from development answers
only. Only runs that were made are reported, as "N development cases" (a sample, not a rate).

  python scripts/eval_langfuse.py dataset
  python scripts/eval_langfuse.py run --label qwen2.5-7b-baseline [--cases LM-2026-00001,LM-2026-00111]
  python scripts/eval_langfuse.py status

Exit codes: 0 done; 1 the run was interrupted (marked incomplete); 2 refused before starting.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

LABEL = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
AGENTS = ("DOCUMENT", "HARDSHIP_INCOME", "OPTIONS")


class Refused(SystemExit):
    def __init__(self, reason: str):
        print(f"refused: {reason}", file=sys.stderr)
        super().__init__(2)


# ---- settings and guards -------------------------------------------------------------------------------------------
def load_env() -> None:
    from loss_mit.serve import load_env_file
    env = Path(os.environ.get("LOSS_MIT_ENV_FILE", ROOT / ".env"))
    if env.exists():
        load_env_file(env)
    os.environ.setdefault("LOSS_MIT_BUILT_DIR", str(ROOT / "data" / "built"))


def guards() -> None:
    """Refuse before any client call (exit 2)."""
    from loss_mit import config
    if config.evaluation_mode():
        raise Refused("LOSS_MIT_EVALUATION_MODE is on; held-out cases must never reach the workbench")
    if not os.environ.get("LOSS_MIT_LANGFUSE_PUBLIC_KEY") or not os.environ.get("LOSS_MIT_LANGFUSE_SECRET_KEY"):
        raise Refused("LOSS_MIT_LANGFUSE_PUBLIC_KEY and LOSS_MIT_LANGFUSE_SECRET_KEY must be set in .env")
    if urlparse(os.environ.get("LOSS_MIT_LANGFUSE_URL", "http://127.0.0.1:3000")).hostname not in LOOPBACK:
        raise Refused("LOSS_MIT_LANGFUSE_URL must be a loopback address (127.0.0.1, localhost or ::1)")


def make_client():
    from langfuse import Langfuse

    from loss_mit.tracing.mask import mask
    return Langfuse(public_key=os.environ["LOSS_MIT_LANGFUSE_PUBLIC_KEY"], secret_key=os.environ["LOSS_MIT_LANGFUSE_SECRET_KEY"],
                    base_url=os.environ.get("LOSS_MIT_LANGFUSE_URL", "http://127.0.0.1:3000"),
                    timeout=max(2, int(float(os.environ.get("LOSS_MIT_LANGFUSE_TIMEOUT_S", "2")))),
                    mask=lambda *, data, **_: mask(data))


def check_reachable(client) -> None:
    try:
        ok = bool(client.auth_check())
    except Exception as e:
        raise Refused(f"the workbench at {os.environ.get('LOSS_MIT_LANGFUSE_URL')} cannot be reached ({type(e).__name__})")
    if not ok:
        raise Refused("the workbench refused the project keys")


# ---- dataset -------------------------------------------------------------------------------------------------------
def answer_key_path() -> Path:
    return Path(os.environ["LOSS_MIT_BUILT_DIR"]) / "answer_key.db"


def answer_key_hash() -> str:
    manifest = Path(os.environ["LOSS_MIT_BUILT_DIR"]) / "manifest.json"
    try:
        return json.loads(manifest.read_text())["built_files"]["answer_key.db"]
    except Exception:
        return hashlib.sha256(answer_key_path().read_bytes()).hexdigest()


def sample_answers(cfg: dict) -> list[dict]:
    """The development answer for each sample case. Any id that is not a development case refuses the whole load."""
    from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository
    repo = AnswerKeyRepository(answer_key_path(), caller="eval_langfuse")
    try:
        out = []
        for cid in cfg["sample_cases"]:
            rows = repo.development_answers(cid)
            if not rows:
                raise Refused(f"{cid} in config/evaluation.yaml is not a development case; only development cases may be used")
            out.append(rows[0])
        return out
    finally:
        repo.close()


def dataset_name(cfg: dict) -> str:
    sample = hashlib.sha256(",".join(sorted(cfg["sample_cases"])).encode()).hexdigest()
    return f"loss-mit-dev-{answer_key_hash()[:8]}-{sample[:8]}"


def build_items(cfg: dict) -> list[dict]:
    """Dataset items exactly as in data-model.md. Nothing else leaves the answer key."""
    from loss_mit.evaluation.scorers import expected_output
    name = dataset_name(cfg)
    return [{"id": f"{name}:{a['case_id']}", "input": {"case_id": a["case_id"]}, "expected_output": expected_output(a),
             "metadata": {"investor": a.get("investor"), "scenario_code": a.get("scenario_code"),
                          "rule_set_version": a.get("rule_set_version")}} for a in sample_answers(cfg)]


def cmd_dataset(client, cfg: dict) -> int:
    name, items = dataset_name(cfg), build_items(cfg)
    try:
        client.get_dataset(name)
    except Exception:
        client.create_dataset(name=name, description="Spec 007 evaluation sample (development cases only).",
                              metadata={"answer_key_sha256": answer_key_hash(), "sample_cases": cfg["sample_cases"],
                                        "items": len(items), "created_by": "scripts/eval_langfuse.py dataset"})
    for it in items:
        client.create_dataset_item(dataset_name=name, **it)
    client.flush()
    print(f"dataset {name}: {len(items)} development cases (answer key {answer_key_hash()[:8]})")
    return 0


# ---- runs ----------------------------------------------------------------------------------------------------------
def existing_runs(client, ds) -> list[dict]:
    """Runs (experiments) recorded on this dataset."""
    out, cursor = [], None
    while True:
        res = client.api.experiments.list(from_start_time=datetime(2020, 1, 1, tzinfo=timezone.utc), dataset_id=ds.id,
                                          fields="core,metadata", limit=100, cursor=cursor)
        for e in res.data:
            out.append(e.dict() if hasattr(e, "dict") else dict(e))
        cursor = getattr(getattr(res, "meta", None), "cursor", None) or getattr(res, "cursor", None)
        if not cursor or not res.data:
            return out


def run_metadata(label: str, **extra) -> dict:
    """Recorded when the run starts (it cannot be changed later). Whether a run finished is shown by `status`: it
    compares the items scored with the cases requested."""
    from loss_mit.graph import settings as S
    agents_cfg = ROOT / "config" / "agents.yaml"
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception:
        commit = ""
    rules = sorted(p.name for p in (ROOT / "rules").glob("*.json"))
    env = S.load_settings().env
    return {"label": label, "provider": os.environ.get(env.get("provider", "LOSS_MIT_MODEL_PROVIDER")) or "ollama",
            "main_model": os.environ.get(env["model"], ""),
            "checker_model": os.environ.get(env["checker_model"], ""),
            "agents_config_sha256": hashlib.sha256(agents_cfg.read_bytes()).hexdigest()[:12],
            "rule_versions": ",".join(rules), "answer_key_sha256": answer_key_hash()[:12], "git_commit": commit,
            **{k: str(v) for k, v in extra.items()}}


def make_service():
    """The real workflow with the real model and an in-process tool server, in a fresh state folder (as agent_report.py)."""
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import llm
    from loss_mit.graph import settings as S
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    from tests.fixtures.agents_env import make_env
    os.environ["LOSS_MIT_WORKFLOW_DIR"] = tempfile.mkdtemp(prefix="eval_langfuse_")
    env = make_env(WorkflowStore(S.workflow_db_path()), AuditLog(S.audit_db_path()), model=llm.get_model("main"))
    return CaseWorkflowService(env, str(S.checkpoint_db_path()))


def run_case(svc, case_id: str) -> dict:
    """Submit the case with the documents it really has (as tests/integration/test_hardship_dev.py), so an incomplete
    package stays incomplete; an intake clerk lets a case waiting for documents go on, as that test does."""
    svc.submit(case_id)
    rec = svc.get(case_id)
    if rec.get("status") == "AWAITING_DOCUMENTS":
        svc.resume(case_id, "intake-clerk-1", True)
        rec = svc.get(case_id)
    return rec


def to_evaluations(scores) -> list:
    from langfuse import Evaluation
    return [Evaluation(name=s.name, value=s.value, comment=s.comment, data_type=s.data_type) for s in scores]


def cmd_run(client, cfg: dict, label: str, cases: list[str] | None, *, service_factory=make_service,
            model_check=None) -> int:
    from loss_mit import tracing
    from loss_mit.evaluation.scorers import score_case
    if not LABEL.match(label or ""):
        raise Refused("--label is required and must match [A-Za-z0-9._-]{1,64}")
    name = dataset_name(cfg)
    try:
        ds = client.get_dataset(name)
    except Exception:
        raise Refused(f"dataset {name} does not exist; run `python scripts/eval_langfuse.py dataset` first")
    if any((r.get("name") == label) for r in existing_runs(client, ds)):
        raise Refused(f"label {label!r} is already used on dataset {name}; labels name exactly one run")
    items = list(ds.items)
    by_case = {(it.input or {}).get("case_id"): it for it in items}
    if cases:
        unknown = [c for c in cases if c not in by_case]
        if unknown:
            raise Refused(f"not in the dataset: {', '.join(unknown)}")
        items = [by_case[c] for c in cases]
    if model_check is None:
        from loss_mit.graph import llm
        model_check = llm.model_available
    if not model_check():
        raise Refused("the model is not available (Ollama not reachable, or no Anthropic API key set); nothing was run")

    import logging
    logging.getLogger("mcp").setLevel(logging.WARNING)       # the in-process tool server logs every request at INFO
    logging.getLogger("httpx").setLevel(logging.WARNING)     # the Anthropic SDK's HTTP client logs every request at INFO
    os.environ["LOSS_MIT_TRACING"] = "on"                    # for this process only
    tracing.reset()
    svc = service_factory()
    tracer = tracing.current()
    flag_map = cfg["flag_map"]
    lines: list[str] = []
    t0 = time.time()
    done = {"n": 0, "failed": 0}

    def task(*, item, **_):
        cid = (item.input or {}).get("case_id")
        tracer.bind_parent(cid, client.get_current_trace_id(), client.get_current_observation_id())
        c0 = time.time()
        try:
            rec = run_case(svc, cid)
        except Exception as e:
            done["failed"] += 1
            rec = {"__error__": f"{type(e).__name__}: {str(e)[:200]}"}
        finally:
            tracer.unbind_parent(cid)
        done["n"] += 1
        rec["__seconds__"] = round(time.time() - c0, 1)
        return rec

    def evaluator(*, input, output, expected_output, metadata, **_):
        record = None if (output or {}).get("__error__") else output
        answer = {**(expected_output or {}), "case_id": (input or {}).get("case_id")}
        scores = score_case(record, answer, flag_map)
        om = next((s.value for s in scores if s.name == "outcome_match"), None)
        lines.append(f"  {answer['case_id']}: outcome_match={om} ({(output or {}).get('__seconds__')}s)")
        print(lines[-1], flush=True)
        return to_evaluations(scores)

    status = "incomplete"
    try:
        result = client.run_experiment(name=name, run_name=label, data=items, task=task, evaluators=[evaluator],
                                       max_concurrency=1, description="spec 007 evaluation run",
                                       metadata=run_metadata(label, cases=len(items)))
        status = "complete"
    except KeyboardInterrupt:
        result = None
    finally:
        tracing.shutdown()
        client.flush()
    took = time.time() - t0
    totals = summarize(result)
    print(f"run {label} on {name}: {status}")
    for k, v in totals.items():
        print(f"  {k}: {v}")
    print(f"state folder (audit log): {os.environ.get('LOSS_MIT_WORKFLOW_DIR', '')}  "
          f"-> python scripts/graph_view.py --state-dir <that folder> --open")
    print(f"total time {took / 60:.1f} min")
    print(f"ran {done['n']} of {len(cfg['sample_cases'])} sample cases (development); 0 held-out cases"
          + (f"; {done['failed']} raised an error" if done["failed"] else ""))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        url = getattr(result, "dataset_run_url", None) if result is not None else None
    if url:
        print(f"open: {url}")
    return 0 if status == "complete" else 1


def summarize(result) -> dict:
    if result is None:
        return {}
    agg: dict[str, list] = {}
    for ir in result.item_results:
        for ev in ir.evaluations or []:
            agg.setdefault(ev.name, []).append(ev.value)
    out = {}
    for k in sorted(agg):
        vals = agg[k]
        if all(isinstance(v, bool) for v in vals):
            out[k] = f"{sum(vals)}/{len(vals)} true"
        elif all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
            out[k] = f"mean {sum(vals) / len(vals):.2f} over {len(vals)}"
        else:
            counts: dict = {}
            for v in vals:
                counts[v] = counts.get(v, 0) + 1
            out[k] = ", ".join(f"{v} {n}" for v, n in sorted(counts.items(), key=lambda x: str(x[0])))
    return out


def cmd_status(client, cfg: dict) -> int:
    name = dataset_name(cfg)
    try:
        ds = client.get_dataset(name)
    except Exception:
        print(f"dataset {name} does not exist yet")
        return 0
    runs = existing_runs(client, ds)
    print(f"dataset {name}: {len(ds.items)} development cases; {len(runs)} run(s)")
    for r in runs:
        md = r.get("metadata") or {}
        scored, asked = r.get("item_count") or r.get("itemCount") or 0, int(md.get("cases") or 0)
        status = "complete" if asked and scored >= asked else "incomplete"
        print(f"  {r.get('name')}: {status} ({scored} of {asked or '?'} cases scored) model={md.get('main_model', '?')} "
              f"started={r.get('start_time') or r.get('startTime')} commit={md.get('git_commit', '?')}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("dataset")
    r = sub.add_parser("run")
    r.add_argument("--label", required=True)
    r.add_argument("--cases", default="")
    sub.add_parser("status")
    a = ap.parse_args(argv)
    load_env()
    guards()
    from loss_mit.evaluation.scorers import load_config
    cfg = load_config()
    client = make_client()
    check_reachable(client)
    if a.cmd == "dataset":
        return cmd_dataset(client, cfg)
    if a.cmd == "run":
        return cmd_run(client, cfg, a.label, [c.strip() for c in a.cases.split(",") if c.strip()] or None)
    return cmd_status(client, cfg)


if __name__ == "__main__":
    sys.exit(main())
