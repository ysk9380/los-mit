"""Shared builders for agent tests: a development case's snapshot and the documents a borrower would attach."""
from loss_mit.graph import settings as S
from loss_mit.graph.prepared_documents import prepared_document
from loss_mit.graph.tools import document_tools as T
from loss_mit.graph.tools.case_tools import get_case_snapshot_tool


def case(case_id: str = "LM-2026-00002", leave_out=()):
    snap = get_case_snapshot_tool(case_id)
    req = T.required_documents([ln["source_document"] for ln in snap["income"]], snap["application"]["hardship_reason_code"],
                               S.load_required_docs().model_dump())
    docs = []
    for t in req:
        if t in leave_out:
            continue
        d = prepared_document(snap, t)
        d.pop("file_name")
        docs.append(d)
    return snap, req, docs
