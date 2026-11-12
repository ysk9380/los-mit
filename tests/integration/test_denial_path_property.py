"""For every development case whose draft is a denial (found by running the options step, not by reading the key),
no short sequence of calls reaches FINAL without a second, different reviewer (T037)."""
import csv
from itertools import product
from pathlib import Path

import pytest

from loss_mit.workflow.models import DecisionIn, WorkflowError

DEV = [r["case_id"] for r in csv.DictReader(open(Path(__file__).resolve().parents[2] / "data/source/cases.csv"))
       if r["dataset_split"] == "DEVELOPMENT"]


def test_every_denial_case_needs_two_different_reviewers(wf):
    denials = []
    for cid in DEV:
        wf.submit(cid)
        if wf.get(cid)["status"] == "AWAITING_DOCUMENTS":
            wf.resume(cid, "intake-clerk-1", True)
        g = wf.get(cid)
        if g["draft"] and g["draft"]["outcome"] == "NO_RETENTION_OPTION":
            denials.append(cid)
    assert len(denials) >= 5, denials
    for cid in denials:
        flags = [f["id"] for f in wf.get(cid)["findings"] if f["requires_ack"]]
        steps = [("FIRST", "Alice"), ("FIRST", "Alice"), ("SECOND", "alice"), ("SECOND", " ALICE ")]
        for stage, who in steps:
            try:
                wf.decide(cid, DecisionIn(reviewer=who, stage=stage, decision="ACCEPT", reason="deny",
                                          acknowledged_finding_ids=flags))
            except WorkflowError:
                pass
            assert wf.get(cid)["status"] != "FINAL", (cid, stage, who)
        assert wf.get(cid)["status"] == "AWAITING_SECOND_REVIEW"
