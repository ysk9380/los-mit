"""Computed deadlines versus the answer key, DEVELOPMENT cases only, through the evaluation package only (T062).
Reported as counts with disagreements listed. The key's application_complete_date has no visible basis (research R6),
so evaluation dates are reported, not forced to match."""
import collections
import csv
from pathlib import Path

import pytest

from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository

SRC = Path(__file__).resolve().parents[2] / "data" / "source"


@pytest.fixture()
def key(built, tmp_path):
    out, _ = built
    r = AnswerKeyRepository(out / "answer_key.db", access_log=tmp_path / "log.db")
    yield r
    r.close()


def test_clock_dates_versus_the_key(wf, key, built_env, capsys):
    dev = [r["case_id"] for r in csv.DictReader(open(SRC / "cases.csv")) if r["dataset_split"] == "DEVELOPMENT"]
    c = collections.Counter()
    off = collections.defaultdict(list)
    for cid in dev:
        wf.submit(cid)
        if wf.get(cid)["status"] == "AWAITING_DOCUMENTS":
            wf.resume(cid, "intake-clerk-1", True)
        mine = {d["name"]: d for d in wf.get(cid)["deadlines"]}
        k = key.development_clock(cid)
        c["n"] += 1
        c["ack_ok"] += mine["ACKNOWLEDGMENT"]["due_date"] == k["acknowledgment_due_date"]
        if mine["ACKNOWLEDGMENT"]["due_date"] != k["acknowledgment_due_date"]:
            off["ack"].append((cid, mine["ACKNOWLEDGMENT"]["due_date"], k["acknowledgment_due_date"]))
        want_inc = k["incomplete_notice_required"] == "True"
        c["incomplete_ok"] += ("INCOMPLETE_NOTICE" in mine) == want_inc
        if k["evaluation_due_date"] and not want_inc and mine["EVALUATION"]["due_date"]:
            c["eval_n"] += 1
            diff = (__import__("datetime").date.fromisoformat(k["evaluation_due_date"]) -
                    __import__("datetime").date.fromisoformat(mine["EVALUATION"]["due_date"])).days
            c["eval_exact"] += diff == 0
            c["eval_key_later"] += diff > 0
            c["eval_key_earlier"] += diff < 0
        if k["dual_tracking_protection"] in ("True", "False") and "DUAL_TRACKING_PROTECTION" in mine:
            c["prot_n"] += 1
            ok = (mine["DUAL_TRACKING_PROTECTION"]["status"] != "NOT_PROTECTED") == (k["dual_tracking_protection"] == "True")
            c["prot_ok"] += ok
            if not ok:
                off["protection"].append((cid, mine["DUAL_TRACKING_PROTECTION"]["status"], k["dual_tracking_protection"],
                                          k["days_complete_app_before_sale"]))
        c["sale_cases"] += bool(k["days_complete_app_before_sale"])
    with capsys.disabled():
        print("\nCLOCK vs KEY (development cases)")
        print(f"  acknowledgment due date: {c['ack_ok']}/{c['n']} exact")
        print(f"  incomplete-notice required: {c['incomplete_ok']}/{c['n']} agree")
        print(f"  evaluation due date (complete applications): {c['eval_exact']}/{c['eval_n']} exact; the key's date is "
              f"later in {c['eval_key_later']} and earlier in {c['eval_key_earlier']} "
              f"(the key's application_complete_date is not derivable from visible fields)")
        print(f"  sale protection: {c['prot_ok']}/{c['prot_n']} agree")
        for k, v in off.items():
            print(f"  disagreements ({k}): {len(v)}", v[:10])
    assert c["ack_ok"] == c["n"] and c["incomplete_ok"] == c["n"]
