"""Drive the API for one clean case and one denial case, then replay one from its log (spec 003 T071).

Runs in-process against the real graph over temporary files; development cases only; no model needed.
  python scripts/demo_case.py [CLEAN_CASE_ID] [DENIAL_CASE_ID]
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("LOSS_MIT_BUILT_DIR", str(ROOT / "data" / "built"))
os.environ["LOSS_MIT_EVALUATION_MODE"] = "off"
os.environ["LOSS_MIT_WORKFLOW_DIR"] = tempfile.mkdtemp(prefix="demo_")

from fastapi.testclient import TestClient  # noqa: E402

from loss_mit.api.app import create_app, default_service  # noqa: E402


def show(title, g):
    d = g["draft"]
    print(f"\n== {title}: {g['case_id']}  status {g['status']}")
    if d:
        print(f"   outcome {d['outcome']}  option {d['recommended_option']}  second review needed: {d['requires_second_review']}")
        for t in d["terms"][:5]:
            print(f"   {t['name']} = {t['value']}   [{t['rule_id']} @ {t['rule_set_version']}, unverified={t['unverified']}]")
        print("   citations:", [(c["fact"], c["document_type"], c["page"]) for c in d["citations"]])
    print("   flags:", [(f["kind"], f["document_type"]) for f in g["findings"] if f["requires_ack"]],
          "| letters:", [(x["letter_type"], x["status"]) for x in g["letters"]])
    if g["checker"]:
        print(f"   checker ({g['checker']['model']}): {g['checker']['verdict']}")
    print("   deadlines:", [(x["name"], x["due_date"], x["status"]) for x in g["deadlines"]])


def main(clean="LM-2026-00001", denial=None):
    c = TestClient(create_app(default_service()))
    c.post("/cases", json={"case_id": clean})
    show("clean case awaiting review", c.get(f"/cases/{clean}").json())
    r = c.post(f"/cases/{clean}/decision", json={"reviewer": "Dana Reviewer", "stage": "FIRST", "decision": "ACCEPT",
                                                  "reason": "Figures match the record.", "acknowledged_finding_ids": []})
    print("   decision ->", r.json()["status"], r.json()["final_outcome"])
    print("   replay from the log alone ->", c.get(f"/cases/{clean}/replay").json())
    if denial:
        c.post("/cases", json={"case_id": denial})
        if c.get(f"/cases/{denial}").json()["status"] == "AWAITING_DOCUMENTS":
            c.post(f"/cases/{denial}/resume", json={"actor": "intake-clerk-1"})
        g = c.get(f"/cases/{denial}").json()
        show("denial case awaiting review", g)
        flags = [f["id"] for f in g["findings"] if f["requires_ack"]]
        body = {"stage": "FIRST", "decision": "ACCEPT", "reason": "No retention option.", "acknowledged_finding_ids": flags}
        print("   first reviewer ->", c.post(f"/cases/{denial}/decision", json={**body, "reviewer": "Alice"}).json()["status"])
        print("   same person as second ->", c.post(f"/cases/{denial}/decision",
              json={**body, "stage": "SECOND", "reviewer": " alice "}).json()["error"]["code"])
        print("   different second reviewer ->", c.post(f"/cases/{denial}/decision",
              json={**body, "stage": "SECOND", "reviewer": "Bob"}).json()["status"])
        print("   replay ->", c.get(f"/cases/{denial}/replay").json())


if __name__ == "__main__":
    main(*(sys.argv[1:3] or ["LM-2026-00001"]))
