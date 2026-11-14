"""The report builder (specs 005 T049 and 006 T036): only what was run is reported, every stopped attempt is listed, a sample is
labelled as a sample, and the report says there is no baseline."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import agent_report as R  # noqa: E402


def row(case, agent="DOCUMENT", outcome="COMPLETED", seconds=10.0, steps=7, accepted=1, rejected=0, observations=0):
    return {"case_id": case, "agent": agent, "outcome": outcome, "seconds": seconds, "steps": steps, "accepted": accepted,
            "rejected": rejected, "observations": observations}


def test_per_agent_counts_means_and_completion():
    rows = [row("C1"), row("C2", rejected=1), row("C3", outcome="STOPPED_UNSUPPORTED", steps=3, seconds=6.0, accepted=0, rejected=2),
            row("C4", outcome="STOPPED_REPEAT", steps=3, seconds=7.0, accepted=0)]
    s = R.summarize(rows)["DOCUMENT"]
    assert s["runs"] == 4 and s["completed"] == 2 and s["completion_rate"] == 0.5
    assert s["outcomes"] == {"COMPLETED": 2, "STOPPED_UNSUPPORTED": 1, "STOPPED_REPEAT": 1}
    assert (s["accepted"], s["rejected"]) == (2, 3)
    assert s["mean_steps"] == pytest.approx((7 + 7 + 3 + 3) / 4) and s["mean_seconds"] == pytest.approx((10 + 10 + 6 + 7) / 4)
    assert sorted(d["case_id"] for d in s["stopped"]) == ["C3", "C4"]


def test_the_rendered_report_lists_every_stopped_attempt_labels_a_sample_and_says_there_is_no_baseline():
    rows = [row("C1"), row("C2", outcome="FELL_BACK_UNAVAILABLE"), row("C9", agent="OPTIONS")]
    text = R.render_report(rows, meta={"DOCUMENT": {"cases": 2, "sample": False}, "OPTIONS": {"cases": 1, "sample": True, "of": 160}},
                           machine="test machine", model="qwen2.5:7b")
    assert "C2: FELL_BACK_UNAVAILABLE" in text and "sample of 1 of 160" in text.lower() and "all 2 development cases" in text.lower()
    assert "no plain-code baseline" in text and "qwen2.5:7b" in text and "test machine" in text


def test_an_agent_that_was_not_run_is_reported_as_not_run_with_no_numbers():
    text = R.render_report([row("C1")], meta={"DOCUMENT": {"cases": 1, "sample": False}}, machine="m", model="x")
    for agent in ("HARDSHIP_INCOME", "OPTIONS", "ASSISTANT"):
        assert f"{agent}" in text and "not run" in text.lower()
    section = text.split("HARDSHIP_INCOME", 1)[1].split("\n## ", 1)[0]
    assert not any(ch.isdigit() for ch in section.replace("HARDSHIP_INCOME", ""))


def test_the_sample_is_fixed_evenly_spaced_and_never_larger_than_the_set():
    ids = [f"LM-{i:03d}" for i in range(160)]
    a = R.evenly_spaced(ids, 40)
    assert a == R.evenly_spaced(list(reversed(ids)), 40) and len(a) == len(set(a)) == 40 and a[0] == "LM-000" and a[1] == "LM-004"
    assert R.evenly_spaced(ids[:5], 40) == ids[:5]
