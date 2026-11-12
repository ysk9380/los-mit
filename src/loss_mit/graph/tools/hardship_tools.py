"""Hardship and income tools (spec 003 FR-010 to FR-012). Decimal arithmetic only; settings come from config."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

from loss_mit.audit.wrap import audited

CENT = Decimal("0.01")


def _d(v) -> Decimal:
    return Decimal(str(v))


@audited("map_hardship_code")
def map_hardship_code(code: str | None, duration_text: str | None, days_past_due, cfg: dict) -> dict:
    """Coded reason -> class; status from the stated duration. A loan under the configured days past due is
    evaluated as IMMINENT_DEFAULT. Unknown code or missing duration for a temporary or disaster hardship gives None
    (the engine then reports the missing input; nothing is guessed)."""
    cls = cfg["codes"].get(code) if code else None
    if cls is None:
        return {"hardship_class": None, "hardship_status": None, "basis": "NONE", "support": "no coded reason"}
    dpd = None if days_past_due is None else int(days_past_due)
    if dpd is not None and dpd < int(cfg["imminent_default_max_dpd"]) and cls in cfg["imminent_default_classes"]:
        return {"hardship_class": "IMMINENT_DEFAULT", "hardship_status": "IMMINENT", "basis": "CODED",
                "support": f"code {code}; {dpd} days past due is under {cfg['imminent_default_max_dpd']}"}
    if cls == "PERMANENT":
        status = "ONGOING"
    else:
        t = (duration_text or "").strip().upper()
        if t == "RESOLVED":
            status = "RESOLVED"
        elif re.match(r"^\d+\s*MONTHS?$", t):
            status = "ONGOING"
        elif t == "UNKNOWN/PERMANENT":
            status = "ONGOING"
        else:
            status = None
    return {"hardship_class": cls, "hardship_status": status, "basis": "CODED",
            "support": f"code {code}; expected duration {duration_text!r}"}


@audited("reconcile_income")
def reconcile_income(lines: list[dict], docs: list[dict], income_fields: dict, tolerance_pct: float,
                     unusable_types: list[str]) -> dict:
    """One evaluation income figure from per-source lines. Per line: documented figure (if the source document is
    usable and maps to a field) vs stated. Within tolerance use stated; beyond it use the lower and flag a
    discrepancy. A line whose source document is missing, unreadable or stale makes the income unresolved."""
    by = {d["document_type"]: d for d in docs}
    total, out_lines, unresolved, discrepancy = Decimal("0"), [], False, False
    for ln in lines:
        src, stated = ln.get("source_document"), ln.get("stated_monthly_gross")
        if stated is None:
            unresolved = True
            out_lines.append({"source": src, "status": "NO_STATED_AMOUNT"})
            continue
        stated = _d(stated)
        doc = by.get(src)
        field = income_fields.get(src or "")
        if doc is None or (not doc.get("received_date") and not doc.get("extracted_fields")) or src in unusable_types:
            unresolved = True
            out_lines.append({"source": src, "stated": str(stated), "status": "SOURCE_DOCUMENT_UNUSABLE"})
            continue
        documented = (doc.get("extracted_fields") or {}).get(field) if field else None
        if documented is None:
            total += stated
            out_lines.append({"source": src, "stated": str(stated), "status": "STATED_ONLY",
                              "used": str(stated), "page_citation": (doc.get("extracted_fields") or {}).get("page_citation")})
            continue
        documented = _d(documented)
        var = (documented - stated) / stated * 100 if stated else Decimal("0")
        cite = (doc.get("extracted_fields") or {}).get("page_citation")
        if abs(var) <= _d(tolerance_pct):
            used, status = stated, "MATCH"
        else:
            used, status, discrepancy = min(stated, documented), "DISCREPANCY", True
        total += used
        out_lines.append({"source": src, "stated": str(stated), "documented": str(documented),
                          "variance_pct": str(var.quantize(CENT, ROUND_HALF_UP)), "status": status,
                          "used": str(used), "page_citation": cite})
    if not lines:
        unresolved = True
    return {"evaluation_income": None if unresolved else str(total.quantize(CENT, ROUND_HALF_UP)),
            "income_basis": "UNRESOLVED" if unresolved else ("LOWER_OF_STATED_AND_DOCUMENTED" if discrepancy
                                                             else "STATED_CONFIRMED_BY_DOCUMENTS"),
            "discrepancy": discrepancy, "unresolved": unresolved, "lines": out_lines}
