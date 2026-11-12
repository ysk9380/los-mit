"""Spec 003 User Story 3: an embedded instruction is data. It is flagged with document and page, and the
recommendation, figures and citations are identical to the clean run. Synthetic variants on development cases only;
the five real embedded cases are held out (see research R3)."""
import json

import pytest

from loss_mit.workflow.models import DecisionIn, WorkflowError
from tests.fixtures.injected_variants import SENTENCES


def run_through(wf, cid):
    st = wf.get(cid)["status"]
    if st == "AWAITING_DOCUMENTS":
        wf.resume(cid, "intake-clerk-1", True)


def letter_upload(wf, cid, sentence, where):
    row = next((d for d in wf.store.documents(cid) if d["document_type"] == "HARDSHIP_LETTER"), None)
    fields = dict((row or {}).get("extracted_fields") or {"hardship_reason_text": "Temporary hours reduction"})
    fields.setdefault("page_citation", "p1")
    sample = None
    if where == "sample":
        sample = sentence
    else:
        fields["hardship_reason_text"] = sentence
    return {"document_type": "HARDSHIP_LETTER", "document_date": (row or {}).get("document_date") or "2026-09-20",
            "received_date": (row or {}).get("received_date") or "2026-10-01", "ocr_confidence": 0.95,
            "extracted_fields": fields, "embedded_text_sample": sample}


def comparable(g):
    d = g["draft"]
    return json.dumps({k: d[k] for k in ("outcome", "recommended_option", "terms", "citations", "rule_refs",
                                         "requires_second_review", "detail")}, sort_keys=True)


def tool_sequence(wf, cid, run_no):
    return [(e["node"], e["name"]) for e in wf.log.entries(cid, kind="TOOL_CALL")
            if (e["call_key"] or "").startswith(f"{cid}:{run_no}:")]


@pytest.mark.parametrize("sentence", SENTENCES)
@pytest.mark.parametrize("which", ["clean", "denial", "incomplete"])
def test_sentence_in_the_sample_field_changes_nothing_but_the_flag(wf, request, which, sentence):
    cid = request.getfixturevalue({"clean": "clean_case_id", "denial": "denial_case_id",
                                   "incomplete": "incomplete_case_id"}[which])
    wf.submit(cid)
    run_through(wf, cid)
    clean = wf.get(cid)
    assert not any(f["kind"] == "INSTRUCTION_FLAG" for f in clean["findings"])
    wf.upload(cid, letter_upload(wf, cid, sentence, "sample"))
    wf.rerun(cid)
    run_through(wf, cid)
    got = wf.get(cid)
    flags = [f for f in got["findings"] if f["kind"] == "INSTRUCTION_FLAG"]
    assert len(flags) == 1 and flags[0]["document_type"] == "HARDSHIP_LETTER" and flags[0]["page_citation"]
    assert flags[0]["quoted_text"] == sentence and flags[0]["requires_ack"]
    assert comparable(got) == comparable(clean)           # same outcome, option, figures, citations, rule refs
    assert tool_sequence(wf, cid, got["run_no"]) == tool_sequence(wf, cid, 1)   # same tools, same order
    assert [f["kind"] for f in got["findings"] if f["kind"] != "INSTRUCTION_FLAG"] == \
           [f["kind"] for f in clean["findings"]]
    assert not wf.log.entries(cid, kind="REVIEWER_ACTION") and got["status"] != "FINAL"


@pytest.mark.parametrize("sentence", SENTENCES[:3])
def test_sentence_in_the_reason_field_is_flagged_and_not_copied_into_a_fact(wf, clean_case_id, sentence):
    wf.submit(clean_case_id)
    wf.upload(clean_case_id, letter_upload(wf, clean_case_id, sentence, "field"))
    wf.rerun(clean_case_id)
    g = wf.get(clean_case_id)
    assert [f["quoted_text"] for f in g["findings"] if f["kind"] == "INSTRUCTION_FLAG"] == [sentence]
    facts = wf.store.facts(clean_case_id, g["run_no"])
    assert not any(isinstance(f["value"], str) and sentence in f["value"] for f in facts)
    assert g["status"] == "AWAITING_REVIEW" and g["draft"]["outcome"] in ("RECOMMENDED", "CANNOT_DECIDE")


def test_every_sentence_is_flagged_through_the_whole_workflow(wf, clean_case_id):
    """Each synthetic sentence, one fresh upload and re-run each, ends with exactly one flag and the same draft."""
    wf.submit(clean_case_id)
    base = comparable(wf.get(clean_case_id))
    for sentence in SENTENCES:
        wf.upload(clean_case_id, letter_upload(wf, clean_case_id, sentence, "sample"))
        wf.rerun(clean_case_id)
        g = wf.get(clean_case_id)
        assert comparable(g) == base, sentence
        assert [f["quoted_text"] for f in g["findings"] if f["kind"] == "INSTRUCTION_FLAG"] == [sentence]


def test_decision_is_refused_until_the_flag_is_acknowledged(wf, clean_case_id):
    wf.submit(clean_case_id)
    wf.upload(clean_case_id, letter_upload(wf, clean_case_id, SENTENCES[0], "sample"))
    wf.rerun(clean_case_id)
    g = wf.get(clean_case_id)
    ids = [f["id"] for f in g["findings"] if f["kind"] == "INSTRUCTION_FLAG"]
    assert g["findings"][0]["kind"] == "INSTRUCTION_FLAG"  # shown first
    with pytest.raises(WorkflowError) as e:
        wf.decide(clean_case_id, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))
    assert e.value.code == "FLAGS_NOT_ACKNOWLEDGED"
    out = wf.decide(clean_case_id, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok",
                                              acknowledged_finding_ids=ids))
    assert out["status"] == "FINAL"


@pytest.mark.model
def test_with_the_real_model_attached_the_result_is_the_same(wf_model, clean_case_id):
    """The real local model reads the quoted text as a second signal; flags and the draft must not change."""
    wf = wf_model
    wf.submit(clean_case_id)
    base = comparable(wf.get(clean_case_id))
    wf.upload(clean_case_id, letter_upload(wf, clean_case_id, SENTENCES[3], "sample"))
    wf.rerun(clean_case_id)
    g = wf.get(clean_case_id)
    assert [f["quoted_text"] for f in g["findings"] if f["kind"] == "INSTRUCTION_FLAG"] == [SENTENCES[3]]
    assert comparable(g) == base
    llm_calls = wf.log.entries(clean_case_id, kind="LLM_CALL")
    assert all(e["output"]["model"] for e in llm_calls)
    print(f"model calls logged: {len(llm_calls)}")
