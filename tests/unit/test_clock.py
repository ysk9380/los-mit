"""Compliance clock, table-driven with hand-computed dates (T061). Reg X values come from the rule file."""
from datetime import date

import pytest

from loss_mit.graph.tools.clock_tools import add_business_days, check_blocked_actions, compute_deadlines
from loss_mit.graph.tools.rules_tools import get_regx_parameters_tool

REGX = get_regx_parameters_tool("2026-10-01")


def rows(received="2026-10-02", sent=None, incomplete=False, complete="2026-10-08", sale=None, first_unpaid=None,
         as_of="2026-10-15", soon=3):
    return {r["name"]: r for r in compute_deadlines(received, sent, incomplete, complete, sale, first_unpaid, as_of,
                                                    soon, REGX)}


def test_regx_values_come_from_the_rule_file():
    p = REGX["parameters"]
    assert tuple(int(p[k]) for k in ("acknowledgment_business_days", "evaluation_calendar_days",
                                     "protection_days_before_sale", "first_notice_min_dpd")) == (5, 30, 37, 120)
    assert REGX["version"] == "2014-framework"


@pytest.mark.parametrize("received,due", [("2026-10-02", "2026-10-09"),     # Friday + 5 business days = next Friday
                                          ("2026-10-07", "2026-10-14"),     # Wednesday, crosses one weekend
                                          ("2026-10-10", "2026-10-16"),     # Saturday: counting starts Monday
                                          ("2026-10-11", "2026-10-16")])    # Sunday
def test_acknowledgment_is_five_business_days(received, due):
    assert rows(received=received)["ACKNOWLEDGMENT"]["due_date"] == due


def test_add_business_days_zero_and_weekend():
    assert add_business_days(date(2026, 10, 9), 0) == date(2026, 10, 9)
    assert add_business_days(date(2026, 10, 9), 1) == date(2026, 10, 12)


def test_evaluation_is_thirty_calendar_days_after_the_complete_application():
    r = rows(complete="2026-10-08")["EVALUATION"]
    assert r["due_date"] == "2026-11-07" and r["source_rule_id"].startswith("REGX 2014-framework")


@pytest.mark.parametrize("as_of,status", [("2026-10-14", "UPCOMING"), ("2026-10-17", "DUE_SOON"),
                                          ("2026-10-20", "DUE_SOON"), ("2026-10-21", "OVERDUE")])
def test_status_boundaries(as_of, status):
    # complete 2026-09-20 -> evaluation due 2026-10-20
    assert rows(received="2026-09-10", complete="2026-09-20", as_of=as_of)["EVALUATION"]["status"] == status


def test_acknowledgment_met_late_and_missing():
    assert rows(sent="2026-10-07")["ACKNOWLEDGMENT"]["status"] == "MET"
    assert rows(sent="2026-10-09")["ACKNOWLEDGMENT"]["status"] == "MET"          # on the due date
    assert rows(sent="2026-10-12")["ACKNOWLEDGMENT"]["status"] == "OVERDUE"      # sent late
    assert rows(sent=None, as_of="2026-10-20")["ACKNOWLEDGMENT"]["status"] == "OVERDUE"


@pytest.mark.parametrize("complete,protected", [("2026-11-23", True), ("2026-11-24", True), ("2026-11-25", False)])
def test_sale_protection_boundary_at_37_days(complete, protected):
    r = rows(received="2026-11-01", complete=complete, sale="2026-12-31")["DUAL_TRACKING_PROTECTION"]
    assert r["due_date"] == "2026-11-24"
    assert bool(r["blocks"]) is protected and (r["status"] != "NOT_PROTECTED") is protected


def test_incomplete_application_gets_an_incomplete_notice_deadline_and_no_evaluation_clock():
    r = rows(incomplete=True, complete=None)
    assert r["INCOMPLETE_NOTICE"]["due_date"] == "2026-10-09"
    assert r["EVALUATION"]["status"] == "CANNOT_COMPUTE" and r["EVALUATION"]["derived_from"] == "application_complete_date"


def test_first_notice_120_days():
    early = rows(first_unpaid="2026-06-01", as_of="2026-09-01")["FIRST_NOTICE_120_DAYS"]
    late = rows(first_unpaid="2026-06-01", as_of="2026-10-15")["FIRST_NOTICE_120_DAYS"]
    assert early["due_date"] == late["due_date"] == "2026-09-29"
    assert early["blocks"] == ["FIRST_NOTICE_OR_FILING"] and late["blocks"] == [] and late["status"] == "MET"


def test_missing_received_date_is_cannot_compute_not_assumed():
    r = {x["name"]: x for x in compute_deadlines(None, None, None, None, None, None, "2026-10-15", 3, REGX)}
    assert r["ACKNOWLEDGMENT"]["status"] == "CANNOT_COMPUTE" and r["ACKNOWLEDGMENT"]["derived_from"] == \
        "application_received_date" and r["ACKNOWLEDGMENT"]["due_date"] is None


def test_same_inputs_same_output():
    assert rows(sale="2026-12-31") == rows(sale="2026-12-31")


def test_blocked_action_names_the_blocking_rule():
    d = list(rows(received="2026-11-01", complete="2026-11-10", sale="2026-12-31").values())
    res = check_blocked_actions(d, "CONTINUE_FORECLOSURE")
    assert res["allowed"] is False and res["blocked_by"][0]["deadline"] == "DUAL_TRACKING_PROTECTION"
    assert res["blocked_by"][0]["rule"].startswith("REGX 2014-framework: protection_days_before_sale")
    assert check_blocked_actions(d, "SEND_LETTER")["allowed"] is True
