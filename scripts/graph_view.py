"""Write the execution graph page (src/loss_mit/viewer/execution.py) for every case in a state folder.

The running API serves the same page per case at /cases/{case_id}/execution (a link on the reviewer's case page);
this script is for state folders the API does not serve, such as an evaluation run's.

    python scripts/graph_view.py --open                                  # the API's state folder (var/workflow)
    python scripts/graph_view.py --state-dir /path/to/eval_langfuse_xxxx --out var/graph_view/sonnet.html
    python scripts/graph_view.py --case LM-2026-00012 --open
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def static_graph():
    """The compiled workflow graph, built over throw-away files (no model is called)."""
    os.environ["LOSS_MIT_WORKFLOW_DIR"] = tempfile.mkdtemp(prefix="graph_view_")
    os.environ.setdefault("LOSS_MIT_BUILT_DIR", str(ROOT / "data" / "built"))
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from loss_mit.graph.build import build_graph
    from loss_mit.viewer.execution import graph_shape
    from loss_mit.workflow.store import WorkflowStore
    from tests.fixtures.agents_env import make_env
    env = make_env(WorkflowStore(S.workflow_db_path()), AuditLog(S.audit_db_path()))
    graph, conn = build_graph(env, str(S.checkpoint_db_path()))
    try:
        return graph_shape(graph)
    finally:
        conn.close()


def read_folder(state: Path, only: str | None):
    def rows(db: Path, sql: str, params=()):
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, params)]
        finally:
            con.close()
    where = " where case_id=?" if only else ""
    audit = rows(state / "audit.db", "select * from audit_entry" + where + " order by seq", (only,) if only else ())
    wf = state / "workflow.db"
    agents = rows(wf, "select * from agent_run" + where + " order by id", (only,) if only else ()) if wf.exists() else []
    return audit, agents


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--state-dir", default=os.environ.get("LOSS_MIT_WORKFLOW_DIR") or str(ROOT / "var" / "workflow"),
                    help="folder holding audit.db and workflow.db (default: the API's state folder)")
    ap.add_argument("--case", help="only this case")
    ap.add_argument("--out", default=str(ROOT / "var" / "graph_view" / "execution.html"))
    ap.add_argument("--open", action="store_true", help="open the page in the browser")
    a = ap.parse_args(argv)
    state = Path(a.state_dir)
    if not (state / "audit.db").exists():
        print(f"no audit.db in {state}", file=sys.stderr)
        return 2
    from loss_mit.viewer.execution import build_page, summarize
    audit, agents = read_folder(state, a.case)
    cases = summarize(audit, agents)
    if not cases:
        print("no cases in that audit log", file=sys.stderr)
        return 2
    nodes, edges = static_graph()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_page(nodes, edges, cases, str(state)))
    print(f"wrote {out} ({len(cases)} case{'s' if len(cases) != 1 else ''})")
    if a.open:
        subprocess.run(["open", str(out)], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
