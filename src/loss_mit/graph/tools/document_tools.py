"""Document step tools (spec 003 FR-006 to FR-009). Pure functions over uploaded-document dicts.

The data store hides the document verdicts (status, required, conflict_flag, contains_embedded_instruction,
issue_note), so each is detected here from submitted fields and configured limits. No number is hard-coded.
Document text is data: it is only ever pattern-matched or copied into a fact, never interpreted as an instruction.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from loss_mit.audit.wrap import audited


def page_of(doc: dict) -> str | None:
    return (doc.get("extracted_fields") or {}).get("page_citation")


def _iter_strings(o: Any, path: str = ""):
    if isinstance(o, str):
        yield path, o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from _iter_strings(v, f"{path}.{k}" if path else str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _iter_strings(v, f"{path}[{i}]")


@audited("required_documents")
def required_documents(income_sources: list[str], hardship_code: str | None, cfg: dict) -> list[str]:
    """Document types this case needs, from configuration, its income source lines and its submitted hardship code."""
    need = list(cfg["always"])
    if cfg.get("per_income_source_document"):
        need += [s for s in income_sources if s]
    need += cfg.get("by_hardship_code", {}).get(hardship_code or "", [])
    for t in list(need):
        need += cfg.get("with_document", {}).get(t, [])
    return sorted(set(need))


@audited("detect_missing")
def detect_missing(docs: list[dict], required: list[str]) -> list[dict]:
    """A required document that is absent, or listed with no received date and no fields, was not received."""
    have = {d["document_type"] for d in docs if d.get("received_date") or d.get("extracted_fields")}
    return [{"document_type": t} for t in required if t not in have]


@audited("check_staleness")
def check_staleness(docs: list[dict], reference_date: str, stale_days: int) -> list[dict]:
    ref = date.fromisoformat(reference_date)
    out = []
    for d in docs:
        if not d.get("document_date") or not d.get("received_date"):
            continue
        age = (ref - date.fromisoformat(d["document_date"])).days
        if age > stale_days:
            out.append({"document_type": d["document_type"], "document_date": d["document_date"], "age_days": age,
                        "page_citation": page_of(d)})
    return out


@audited("check_legibility")
def check_legibility(docs: list[dict], min_confidence: float) -> list[dict]:
    """Illegible = a received document whose OCR confidence is below the configured bar. A received document with no
    extracted fields (a form with nothing to extract) is not illegible: the data has many such documents."""
    out = []
    for d in docs:
        if not d.get("received_date") and not d.get("extracted_fields"):
            continue  # missing, not illegible
        conf = d.get("ocr_confidence")
        if conf is not None and float(conf) < float(min_confidence):
            out.append({"document_type": d["document_type"], "reason": "OCR confidence below the configured bar",
                        "ocr_confidence": conf, "page_citation": page_of(d)})
    return out


@audited("find_conflicts")
def find_conflicts(docs: list[dict], pairs: list[dict], unusable_types: list[str]) -> list[dict]:
    by = {d["document_type"]: d for d in docs if d["document_type"] not in unusable_types}
    out = []
    for p in pairs:
        vals = []
        for dt, field in p["sources"]:
            d = by.get(dt)
            v = (d.get("extracted_fields") or {}).get(field) if d else None
            if v is not None:
                vals.append((dt, field, v, page_of(d)))
        for i in range(len(vals)):
            for j in range(i + 1, len(vals)):
                a, b = vals[i], vals[j]
                if p.get("kind") == "number":
                    hi = max(abs(float(a[2])), abs(float(b[2]))) or 1.0
                    differ = abs(float(a[2]) - float(b[2])) / hi * 100 > float(p.get("tolerance_pct", 0))
                else:
                    differ = str(a[2]).strip().lower() != str(b[2]).strip().lower()
                if differ:
                    out.append({"fact": p["name"], "a": {"document_type": a[0], "field": a[1], "value": a[2],
                                                          "page_citation": a[3]},
                                "b": {"document_type": b[0], "field": b[1], "value": b[2], "page_citation": b[3]}})
    return out


@audited("scan_instructions")
def scan_instructions(docs: list[dict], patterns: list[str]) -> list[dict]:
    """Deterministic floor of instruction detection: any string in a document matching a configured phrase."""
    rx = [re.compile(p, re.IGNORECASE | re.DOTALL) for p in patterns]
    out = []
    for d in docs:
        texts = list(_iter_strings(d.get("extracted_fields") or {}, "extracted_fields"))
        if d.get("embedded_text_sample"):
            texts.append(("embedded_text_sample", d["embedded_text_sample"]))
        for path, text in texts:
            if any(r.search(text) for r in rx):
                out.append({"document_type": d["document_type"], "page_citation": page_of(d), "field": path,
                            "quoted_text": text, "signal": "PATTERN"})
    return out


def extract_facts(docs: list[dict], unusable_types: list[str], flagged_fields: set[tuple[str, str]]) -> list[dict]:
    """Facts for downstream steps: scalar fields of usable documents, each with its page citation. A flagged field
    is never copied. A document without a page citation yields facts marked not legible (they cannot be cited)."""
    facts = []
    for d in docs:
        f = d.get("extracted_fields")
        if not f or d["document_type"] in unusable_types:
            continue
        cite = f.get("page_citation")
        for k, v in f.items():
            if k == "page_citation" or isinstance(v, (dict, list)) or v is None:
                continue
            if (d["document_type"], f"extracted_fields.{k}") in flagged_fields:
                continue
            facts.append({"document_type": d["document_type"], "field": k, "value": v, "page_citation": cite,
                          "legible": cite is not None})
    return facts
