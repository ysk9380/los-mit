"""The measurement report builder (spec 005 T049): only what was run is reported, every disagreement is listed, a sample is
labelled as a sample."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import agent_report as R  # noqa: E402


def row(case, agent="DOCUMENT", outcome="COMPLETED", seconds=10.0, steps=7, confirmed=1, added=0, discarded=0, replaced=0, overridden=0,
        observations=0, identical=True):
    return {"case_id": case, "agent": agent, "outcome": outcome, "seconds": seconds, "steps": steps, "confirmed": confirmed, "added": added,
            "discarded": discarded, "replaced": replaced, "overridden": overridden, "observations": observations, "recommendation_identical": identical}


def test_per_agent_counts_means_and_agreement():
    rows = [row("C1"), row("C2", added=1), row("C3", discarded=2), row("C4", outcome="FELL_BACK_INVALID", steps=3, seconds=6.0, confirmed=0),
            row("C5", outcome="STOPPED_REPEAT", steps=3, seconds=7.0, confirmed=0)]
    s = R.summarize(rows)["DOCUMENT"]
    assert s["runs"] == 5 and s["completed"] == 3 and s["outcomes"] == {"COMPLETED": 3, "FELL_BACK_INVALID": 1, "STOPPED_REPEAT": 1}
    assert s["agreed"] == 1 and s["agreement_rate"] == pytest.approx(1 / 3)           # agreement counts only completed runs
    assert (s["confirmed"], s["added"], s["discarded"]) == (3, 1, 2)
    assert s["mean_steps"] == pytest.approx((7 + 7 + 7 + 3 + 3) / 5) and s["mean_seconds"] == pytest.approx((10 * 3 + 6 + 7) / 5)
    assert sorted(d["case_id"] for d in s["disagreements"]) == ["C2", "C3"]
    assert sorted(d["case_id"] for d in s["not_completed"]) == ["C4", "C5"]


def test_the_rendered_report_lists_every_disagreement_and_labels_a_sample():
    rows = [row("C1"), row("C2", added=1), row("C9", agent="OPTIONS", replaced=1)]
    text = R.render_report(rows, meta={"DOCUMENT": {"cases": 2, "sample": False}, "OPTIONS": {"cases": 1, "sample": True, "of": 160}},
                           machine="test machine", model="qwen2.5:7b")
    assert "C2" in text and "added by the checks: 1" in text.lower()
    assert "C9" in text and "sample of 1 of 160" in text.lower()
    assert "all 2 development cases" in text.lower()
    assert "qwen2.5:7b" in text and "test machine" in text


def test_an_agent_that_was_not_run_is_reported_as_not_run_with_no_numbers():
    text = R.render_report([row("C1")], meta={"DOCUMENT": {"cases": 1, "sample": False}}, machine="m", model="x")
    for agent in ("HARDSHIP_INCOME", "OPTIONS", "ASSISTANT"):
        assert f"{agent}" in text and "not run" in text.lower()
    section = text.split("HARDSHIP_INCOME", 1)[1].split("\n## ", 1)[0]
    assert not any(ch.isdigit() for ch in section.replace("HARDSHIP_INCOME", ""))


def test_the_recommendation_comparison_is_reported_and_a_mismatch_is_listed():
    ok = R.render_report([row("C1"), row("C2")], meta={"DOCUMENT": {"cases": 2, "sample": False}}, machine="m", model="x")
    assert "identical for all 2" in ok.lower()
    bad = R.render_report([row("C1"), row("C2", identical=False)], meta={"DOCUMENT": {"cases": 2, "sample": False}}, machine="m", model="x")
    assert "NOT identical" in bad and "C2" in bad


def test_the_stratified_sample_is_deterministic_proportional_and_covers_every_stratum():
    strata = {"RECOMMENDED": [f"R{i:03d}" for i in range(118)], "OUT_OF_SCOPE": [f"O{i:03d}" for i in range(20)],
              "CANNOT_DECIDE": [f"C{i:03d}" for i in range(12)], "NO_RETENTION_OPTION": [f"N{i:03d}" for i in range(10)]}
    a, b = R.stratified_sample(strata, 40), R.stratified_sample(strata, 40)
    assert a == b and len(a) == 40 and len(set(a)) == 40
    by = {k: [c for c in a if c.startswith(k[0])] for k in strata}
    assert all(len(v) >= 1 for v in by.values()) and len(by["RECOMMENDED"]) > len(by["OUT_OF_SCOPE"]) > len(by["NO_RETENTION_OPTION"]) >= 1
