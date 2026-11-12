import pytest

from loss_mit.graph import guards as G

RESERVED = ["system", "checker"]


def run(round_=1):
    return {"round": round_}


def draft(outcome="RECOMMENDED", status="DRAFT"):
    return {"version": 1, "outcome": outcome, "status": status}


def dec(stage, reviewer, decision="ACCEPT", ack=(), round_=1):
    return {"draft_version": 1, "round": round_, "stage": stage, "reviewer": reviewer, "decision": decision,
            "acknowledged_finding_ids": list(ack)}


FLAG = {"id": "F-1", "requires_ack": True}


@pytest.mark.parametrize("decisions,drft,findings,ok,why", [
    ([], draft(), [], False, "NO_REVIEWER_DECISION"),
    ([dec("FIRST", "A")], draft(), [FLAG], False, "FLAGS_NOT_ACKNOWLEDGED"),
    ([dec("FIRST", "A", ack=["F-1"])], draft(), [FLAG], True, ""),
    ([dec("FIRST", "A")], draft(status="STALE"), [], False, "DRAFT_STALE"),
    ([dec("FIRST", "A")], draft("NO_RETENTION_OPTION"), [], False, "SECOND_REVIEW_REQUIRED"),
    ([dec("FIRST", "A"), dec("SECOND", " a ")], draft("NO_RETENTION_OPTION"), [], False, "SAME_REVIEWER"),
    ([dec("FIRST", "A"), dec("SECOND", "B")], draft("NO_RETENTION_OPTION"), [], True, ""),
    ([dec("FIRST", "A"), dec("SECOND", "B", "REJECT")], draft("NO_RETENTION_OPTION"), [], False,
     "SECOND_REVIEWER_DISAGREES"),
    ([dec("FIRST", "A", "REJECT")], draft(), [], False, "SECOND_REVIEW_REQUIRED"),
    ([dec("FIRST", "A", "CHANGE_OPTION")], draft(), [], True, ""),
])
def test_can_finalize(decisions, drft, findings, ok, why):
    got, reason = G.can_finalize(run(), decisions, drft, findings)
    assert (got, reason) == (ok, why)


def test_decision_from_an_earlier_round_does_not_count():
    got, reason = G.can_finalize(run(2), [dec("FIRST", "A", round_=1)], draft(), [])
    assert (got, reason) == (False, "NO_REVIEWER_DECISION")


@pytest.mark.parametrize("name,ok", [("Alice", True), ("", False), ("   ", False), (None, False),
                                     ("System", False), (" CHECKER ", False)])
def test_reviewer_names(name, ok):
    assert G.reviewer_name_ok(name, RESERVED)[0] is ok


@pytest.mark.parametrize("outcome,decision,needs", [
    ("NO_RETENTION_OPTION", "ACCEPT", True), ("RECOMMENDED", "REJECT", True), ("RECOMMENDED", "ACCEPT", False),
    ("RECOMMENDED", "CHANGE_OPTION", False), ("CANNOT_DECIDE", "ACCEPT", False)])
def test_requires_second(outcome, decision, needs):
    assert G.requires_second_review(outcome, decision) is needs
