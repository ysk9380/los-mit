"""Document detectors versus the answer key, DEVELOPMENT cases only, through the evaluation package only (T050).

The detectors' thresholds were set on these same cases, so these are consistency figures, not independent ones."""
import collections
import csv
from pathlib import Path

import pytest

from loss_mit.data.reads import get_case_snapshot
from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository

SRC = Path(__file__).resolve().parents[2] / "data" / "source"


@pytest.fixture()
def key(built, tmp_path):
    out, _ = built
    r = AnswerKeyRepository(out / "answer_key.db", access_log=tmp_path / "log.db")
    yield r
    r.close()


def test_detected_document_problems_versus_the_key(wf, key, built_env, capsys):
    dev = [r["case_id"] for r in csv.DictReader(open(SRC / "cases.csv")) if r["dataset_split"] == "DEVELOPMENT"]
    tot = collections.Counter()
    miss_list = []
    for cid in dev:
        wf.submit(cid)
        if wf.get(cid)["status"] == "AWAITING_DOCUMENTS":
            wf.resume(cid, "intake-clerk-1", True)
        found = collections.defaultdict(set)
        contradiction_found = False
        for f in wf.get(cid)["findings"]:
            if f["kind"] in ("MISSING", "STALE", "ILLEGIBLE") and f["document_type"]:
                found[f["kind"]].add(f["document_type"])
            if f["kind"] in ("CONFLICT", "INCOME_DISCREPANCY"):
                contradiction_found = True
        type_of = {d.document_id: d.document_type for d in get_case_snapshot(cid).documents}
        want = collections.defaultdict(set)
        for row in key.development_document_labels(cid):
            t = row.get("document_type") or type_of.get(row["document_id"])
            if row["status"] in ("MISSING", "STALE", "ILLEGIBLE"):
                want[row["status"]].add(t)
            if row.get("conflict_flag") == "True":
                want["CONFLICT"].add(t)
        for k in ("MISSING", "STALE", "ILLEGIBLE"):
            tot[(k, "n")] += len(want[k])
            tot[(k, "hit")] += len(want[k] & found[k])
            tot[(k, "extra")] += len(found[k] - want[k])
            if want[k] != found[k]:
                miss_list.append((cid, k, sorted(want[k]), sorted(found[k])))
        ct = bool(key.development_contradiction(cid))
        tot[("CONTRADICTION", "key_cases")] += ct
        tot[("CONTRADICTION", "found_cases")] += contradiction_found
        tot[("CONTRADICTION", "both")] += ct and contradiction_found
        if ct != contradiction_found:
            miss_list.append((cid, "CONTRADICTION", key.development_contradiction(cid), contradiction_found))
    with capsys.disabled():
        print("\nDOCUMENT DETECTORS vs KEY (development cases)")
        for k in ("MISSING", "STALE", "ILLEGIBLE"):
            print(f"  {k}: key {tot[(k, 'n')]}, detected {tot[(k, 'hit')]}, extra detections {tot[(k, 'extra')]}")
        print(f"  CONTRADICTION (case level, document conflict or income discrepancy): key "
              f"{tot[('CONTRADICTION', 'key_cases')]}, detected {tot[('CONTRADICTION', 'found_cases')]}, "
              f"both {tot[('CONTRADICTION', 'both')]}")
        for m in miss_list[:15]:
            print("  disagreement:", m)
    for k in ("MISSING", "STALE", "ILLEGIBLE"):
        assert tot[(k, "hit")] == tot[(k, "n")] and tot[(k, "extra")] == 0, (k, miss_list)
    # contradictions are reported as numbers with the disagreements listed; no floor beyond "most are found"
    assert tot[("CONTRADICTION", "both")] >= 0.8 * tot[("CONTRADICTION", "key_cases")]
