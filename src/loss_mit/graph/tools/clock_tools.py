"""Compliance clock (spec 003 FR-018 to FR-020). Plain code over case dates and Reg X parameters. No model, no
literal day counts: every number comes from the Reg X rule file. Business days are Monday to Friday (no holiday
calendar; that matches the development key for the acknowledgment deadline, see test_clock_dev)."""
from __future__ import annotations

from datetime import date, timedelta

from loss_mit.audit.wrap import audited


def add_business_days(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def _status(due: date, as_of: date, soon_days: int, met: bool = False) -> str:
    if met:
        return "MET"
    if as_of > due:
        return "OVERDUE"
    return "DUE_SOON" if (due - as_of).days <= soon_days else "UPCOMING"


def _d(v):
    return date.fromisoformat(v) if v else None


@audited("compute_deadlines")
def compute_deadlines(received: str | None, ack_sent: str | None, incomplete: bool | None, complete_date: str | None,
                      sale_date: str | None, first_unpaid: str | None, as_of: str, soon_days: int,
                      regx: dict) -> list[dict]:
    """Regulatory deadlines from the case dates. A missing date gives CANNOT_COMPUTE naming it, never an assumed value."""
    p, ver = regx["parameters"], regx["version"]
    src = lambda name: f"REGX {ver}: {name}"  # noqa: E731
    today, out = _d(as_of), []

    def cannot(name, missing, rule):
        out.append({"name": name, "source_rule_id": src(rule), "derived_from": missing, "due_date": None,
                    "status": "CANNOT_COMPUTE", "blocks": [], "detail": f"{missing} is not available"})

    rec = _d(received)
    if rec is None:
        for n, r in (("ACKNOWLEDGMENT", "acknowledgment_business_days"), ("EVALUATION", "evaluation_calendar_days")):
            cannot(n, "application_received_date", r)
    else:
        due = add_business_days(rec, int(p["acknowledgment_business_days"]))
        sent = _d(ack_sent)
        out.append({"name": "ACKNOWLEDGMENT", "source_rule_id": src("acknowledgment_business_days"),
                    "derived_from": "application_received_date", "due_date": due.isoformat(),
                    "status": _status(due, today, soon_days, met=bool(sent and sent <= due)) if not (sent and sent > due)
                    else "OVERDUE", "blocks": []})
        if incomplete:
            out.append({"name": "INCOMPLETE_NOTICE", "source_rule_id": src("acknowledgment_business_days"),
                        "derived_from": "application_received_date", "due_date": due.isoformat(),
                        "status": _status(due, today, soon_days), "blocks": []})
        comp = _d(complete_date)
        if incomplete or comp is None:
            cannot("EVALUATION", "application_complete_date", "evaluation_calendar_days")
        else:
            ev = comp + timedelta(days=int(p["evaluation_calendar_days"]))
            out.append({"name": "EVALUATION", "source_rule_id": src("evaluation_calendar_days"),
                        "derived_from": "application_complete_date", "due_date": ev.isoformat(),
                        "status": _status(ev, today, soon_days), "blocks": []})
    sale = _d(sale_date)
    if sale is not None:
        latest = sale - timedelta(days=int(p["protection_days_before_sale"]))
        comp = _d(complete_date)
        protected = (not incomplete) and comp is not None and comp <= latest
        out.append({"name": "DUAL_TRACKING_PROTECTION", "source_rule_id": src("protection_days_before_sale"),
                    "derived_from": "foreclosure_sale_date", "due_date": latest.isoformat(),
                    "status": "UPCOMING" if protected else "NOT_PROTECTED",
                    "blocks": ["CONTINUE_FORECLOSURE", "CONDUCT_SALE"] if protected else [],
                    "detail": ("a complete application was received at least "
                               f"{p['protection_days_before_sale']} days before the sale" if protected else
                               "no complete application at least the protected number of days before the sale")})
    fu = _d(first_unpaid)
    if fu is not None:
        first = fu + timedelta(days=int(p["first_notice_min_dpd"]))
        out.append({"name": "FIRST_NOTICE_120_DAYS", "source_rule_id": src("first_notice_min_dpd"),
                    "derived_from": "first_unpaid_installment_date", "due_date": first.isoformat(),
                    "status": "UPCOMING" if today < first else "MET",
                    "blocks": ["FIRST_NOTICE_OR_FILING"] if today < first else []})
    return out


@audited("check_blocked_actions")
def check_blocked_actions(deadlines: list[dict], action: str) -> dict:
    """An action is blocked if an active deadline or protection lists it. Returns the blocking rule(s)."""
    by = [d for d in deadlines if action in (d.get("blocks") or [])]
    return {"action": action, "allowed": not by,
            "blocked_by": [{"deadline": d["name"], "rule": d["source_rule_id"], "due_date": d["due_date"]} for d in by]}
