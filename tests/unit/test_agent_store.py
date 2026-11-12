"""agent_run, assistant_exchange and finding.source (spec 005 T010)."""
import sqlite3

import pytest

from loss_mit.workflow.store import WorkflowStore

OUTCOMES = ["COMPLETED", "STOPPED_STEPS", "STOPPED_TIME", "STOPPED_REPEAT", "FELL_BACK_UNAVAILABLE", "FELL_BACK_INVALID", "DISABLED"]


@pytest.fixture()
def st(tmp_path):
    s = WorkflowStore(tmp_path / "w.db")
    s.create_run("C1", {})
    return s


def run_row(**kw):
    base = dict(agent="DOCUMENT", model="fake", outcome="COMPLETED", steps=[{"n": 1, "tool": "x"}], answer={"missing": []},
                reconciliation={"confirmed": [], "added": [], "discarded": []}, seconds=1.2)
    base.update(kw)
    return base


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_every_documented_outcome_is_accepted(st, outcome):
    st.put_agent_run("C1", 1, **run_row(outcome=outcome))
    assert st.agent_runs("C1", 1)[-1]["outcome"] == outcome


def test_an_unknown_outcome_or_agent_is_refused(st):
    with pytest.raises(sqlite3.DatabaseError):
        st.put_agent_run("C1", 1, **run_row(outcome="WENT_FINE"))
    with pytest.raises(sqlite3.DatabaseError):
        st.put_agent_run("C1", 1, **run_row(agent="BOSS"))


def test_runs_round_trip_in_order(st):
    st.put_agent_run("C1", 1, **run_row(agent="DOCUMENT"))
    st.put_agent_run("C1", 1, **run_row(agent="OPTIONS", outcome="FELL_BACK_INVALID", answer=None))
    rows = st.agent_runs("C1", 1)
    assert [r["agent"] for r in rows] == ["DOCUMENT", "OPTIONS"]
    assert rows[0]["steps"] == [{"n": 1, "tool": "x"}] and rows[0]["answer"] == {"missing": []} and rows[1]["answer"] is None
    assert rows[0]["reconciliation"]["confirmed"] == [] and rows[0]["seconds"] == 1.2
    assert st.agent_runs("C1", 2) == []


def test_finding_source_defaults_to_checks_and_is_limited(st):
    f = st.replace_findings("C1", 1, [{"kind": "MISSING", "detail": "x", "document_type": "IRS_4506C"},
                                      {"kind": "STALE", "detail": "y", "source": "BOTH"}])
    got = {x["kind"]: x["source"] for x in st.findings("C1", 1)}
    assert got == {"MISSING": "CHECKS", "STALE": "BOTH"}
    with pytest.raises(sqlite3.DatabaseError):
        st.replace_findings("C1", 1, [{"kind": "MISSING", "detail": "z", "source": "MAGIC"}])


def test_an_agent_observation_is_a_valid_finding_kind(st):
    st.add_findings("C1", 1, [{"kind": "AGENT_OBSERVATION", "detail": "fixed sentence", "source": "AGENT"}])
    f = st.findings("C1", 1)[0]
    assert f["kind"] == "AGENT_OBSERVATION" and f["source"] == "AGENT" and f["requires_ack"] is False


def test_assistant_exchanges_round_trip(st):
    st.put_exchange("C1", 1, reviewer="Dana", question="why?", answerable=True, answer="because", citations=[{"kind": "RULE", "ref": "R-1"}],
                    steps=[{"n": 1, "tool": "get_term"}], verified=True)
    e = st.exchanges("C1")[0]
    assert e["reviewer"] == "Dana" and e["verified"] is True and e["citations"] == [{"kind": "RULE", "ref": "R-1"}] and e["asked_at"]
