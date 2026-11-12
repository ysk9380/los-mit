"""Synthetic page text (spec 005, research R5): a document's visible extracted fields rendered into lines with a page marker.
Nothing is authored and no answer-class field is read; the hardship letter's narrative uses the application's visible
`hardship_description` and dates. Instruction-like text is still rendered (it is data) and marked so a caller can quote it
as untrusted rather than hand it to a model as plain text."""
from __future__ import annotations

import re
from typing import Any, Optional


def _label(key: str) -> str:
    return key.replace("_", " ").capitalize()


def render_page_text(document: dict, application: Optional[dict] = None, patterns: Optional[list[str]] = None) -> dict:
    rx = [re.compile(p, re.IGNORECASE | re.DOTALL) for p in (patterns or [])]
    fields: dict[str, Any] = document.get("extracted_fields") or {}
    page = fields.get("page_citation")
    marker = f"[{page}] " if page else ""
    raw: list[str] = [f"{marker}{_label(k)}: {fields[k]}" for k in sorted(fields)
                      if k != "page_citation" and not isinstance(fields[k], (dict, list)) and fields[k] is not None]
    if document.get("document_type") == "HARDSHIP_LETTER" and application:
        if application.get("hardship_description"):
            raw.append(f"{marker}Narrative: {application['hardship_description']}")
        if application.get("hardship_start_date"):
            raw.append(f"{marker}Started: {application['hardship_start_date']}")
    if document.get("embedded_text_sample"):
        raw.append(f"{marker}Note: {document['embedded_text_sample']}")
    lines = [{"text": t, "instruction_like": any(r.search(t) for r in rx)} for t in raw]
    return {"document_type": document.get("document_type"), "page": page, "lines": lines}
