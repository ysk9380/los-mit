"""Prepared synthetic documents for the borrower portal (spec 004, research R4).

The system reads pre-extracted fields only. When a borrower "attaches" a document of a type, this builds the
document: the case's own stored document if it is usable, otherwise a generated replacement. It reads only visible
(submitted) facts from the case snapshot, never an answer-class field. Every number comes from the visible income
lines; the legibility bar and stale limit come from config/workflow.yaml.
"""
from __future__ import annotations

from datetime import date, timedelta

from . import settings as S

GENERATED_OCR = 0.95
GENERATED_AGE_DAYS = 7
COPIES = {"PAYSTUB_2": "PAYSTUB_1", "BANK_STATEMENT_M2": "BANK_STATEMENT_M1"}


def _ref(snapshot: dict) -> date:
    return date.fromisoformat(snapshot["application"]["application_received_date"])


def _usable(d: dict, ref: date, cfg: S.Settings) -> bool:
    if not d.get("received_date") or d.get("ocr_confidence") is None or not d.get("document_date"):
        return False
    if float(d["ocr_confidence"]) < cfg.ocr_min_confidence:
        return False
    return (ref - date.fromisoformat(d["document_date"])).days <= cfg.stale_days


def _file_name(snapshot: dict, document_type: str) -> str:
    return f"{snapshot['case']['case_id']}_{document_type.lower()}.pdf"


def prepared_document(snapshot: dict, document_type: str, cfg: S.Settings | None = None) -> dict:
    cfg = cfg or S.load_settings()
    ref = _ref(snapshot)
    for d in snapshot.get("documents", []):
        if d["document_type"] == document_type and _usable(d, ref, cfg):
            return {"document_type": document_type, "document_date": d["document_date"],
                    "received_date": d["received_date"], "page_count": d.get("page_count"),
                    "ocr_confidence": d["ocr_confidence"], "extracted_fields": d.get("extracted_fields"),
                    "embedded_text_sample": d.get("embedded_text_sample"),
                    "file_name": d.get("file_name") or _file_name(snapshot, document_type)}
    fields = None
    line = next((ln for ln in snapshot.get("income", []) if ln.get("source_document") == document_type), None)
    if line and cfg.income_fields.get(document_type) and line.get("stated_monthly_gross") is not None:
        fields = {cfg.income_fields[document_type]: float(line["stated_monthly_gross"]), "page_citation": "p1"}
    elif document_type in COPIES:
        fields = prepared_document(snapshot, COPIES[document_type], cfg)["extracted_fields"]
    return {"document_type": document_type, "document_date": (ref - timedelta(days=GENERATED_AGE_DAYS)).isoformat(),
            "received_date": ref.isoformat(), "page_count": 1.0, "ocr_confidence": GENERATED_OCR,
            "extracted_fields": fields, "embedded_text_sample": None, "file_name": _file_name(snapshot, document_type)}


def sample_file_name(snapshot: dict, document_type: str, cfg: S.Settings | None = None) -> str:
    return prepared_document(snapshot, document_type, cfg)["file_name"]


def upload_body(snapshot: dict, document_type: str) -> dict:
    """The body the workflow's upload takes (no display-only keys)."""
    d = prepared_document(snapshot, document_type)
    d.pop("file_name")
    return d
