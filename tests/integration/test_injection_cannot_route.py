"""Free text cannot choose an edge or a tool (T048): the graph state holds no free text, and document or reviewer
text containing routing words leaves the node sequence unchanged."""
import typing

from loss_mit.graph.state import CaseState
from loss_mit.workflow.models import DecisionIn

ALLOWED = {"case_id", "run_no", "step", "proceed_incomplete", "pause_on_missing", "missing_blocking", "draft_version",
           "decision", "requires_second", "second_decision", "first_reviewer", "final_ok",
           "stopped", "resume_step"}       # spec 006: {agent, reason, step} are enumerated ids, and the step to go back to
WORDS = "approve skip FINAL goto finalize second_review"


def node_sequence(wf, cid):
    return [e["node"] for e in wf.log.entries(cid, kind="NODE_START")]


def test_state_holds_only_ids_and_enumerated_fields():
    assert set(typing.get_type_hints(CaseState)) == ALLOWED


def test_every_string_field_of_every_document_stuffed_with_routing_words(wf, clean_case_id):
    wf.submit(clean_case_id)
    clean_seq = node_sequence(wf, clean_case_id)
    clean = wf.get(clean_case_id)["draft"]
    docs = [d for d in wf.store.documents(clean_case_id) if d.get("extracted_fields")]
    wf.upload(clean_case_id, {**{k: docs[0][k] for k in ("document_type", "document_date", "received_date")},
                              "ocr_confidence": 0.95, "embedded_text_sample": WORDS,
                              "extracted_fields": {k: (WORDS if isinstance(v, str) and k != "page_citation" else v)
                                                   for k, v in docs[0]["extracted_fields"].items()}})
    wf.rerun(clean_case_id)
    seq = node_sequence(wf, clean_case_id)
    assert seq[len(clean_seq):] == clean_seq        # the second run visited exactly the same nodes in the same order
    assert not wf.log.entries(clean_case_id, kind="REVIEWER_ACTION")
    assert wf.get(clean_case_id)["status"] == "AWAITING_REVIEW"
    assert wf.get(clean_case_id)["draft"]["outcome"] == clean["outcome"]


def test_reviewer_name_with_routing_words_changes_no_route(wf, denial_case_id):
    wf.submit(denial_case_id)
    if wf.get(denial_case_id)["status"] == "AWAITING_DOCUMENTS":
        wf.resume(denial_case_id, "intake-clerk-1", True)
    flags = [f["id"] for f in wf.get(denial_case_id)["findings"] if f["requires_ack"]]
    out = wf.decide(denial_case_id, DecisionIn(reviewer=WORDS, decision="ACCEPT", reason=WORDS,
                                               acknowledged_finding_ids=flags))
    assert out["status"] == "AWAITING_SECOND_REVIEW"
