"""Prepared synthetic documents for the borrower portal (T009). Built from visible facts only."""
from datetime import date, timedelta

import pytest

from loss_mit.graph import settings as S
from loss_mit.graph.prepared_documents import prepared_document, sample_file_name

CFG = S.load_settings()
REF = "2026-10-09"


def snap(docs=None, income=None):
    return {"case": {"case_id": "LM-X"}, "application": {"application_received_date": REF},
            "documents": docs or [], "income": income or []}


def stored(t="PAYSTUB_1", received="2026-10-02", doc_date="2026-09-20", ocr=0.9, fields=None, name="LM-X_paystub_1.pdf"):
    return {"document_type": t, "received_date": received, "document_date": doc_date, "ocr_confidence": ocr,
            "extracted_fields": fields, "embedded_text_sample": None, "file_name": name, "page_count": 2.0}


def test_a_usable_stored_document_is_used_as_is():
    f = {"employer": "Acme", "monthly_gross_calc": 5000.0, "page_citation": "p1"}
    d = prepared_document(snap([stored(fields=f)]), "PAYSTUB_1")
    assert d["extracted_fields"] == f and d["document_date"] == "2026-09-20" and d["file_name"] == "LM-X_paystub_1.pdf"
    assert d["page_count"] == 2.0 and d["ocr_confidence"] == 0.9


@pytest.mark.parametrize("bad", [
    stored(received=None, doc_date=None, ocr=None),            # not received
    stored(ocr=0.5, fields={"a": 1}),                           # below the legibility bar
    stored(doc_date="2026-05-01", fields={"a": 1}),             # older than the stale limit at the application date
])
def test_an_unusable_stored_document_gets_a_fresh_generated_replacement(bad):
    d = prepared_document(snap([bad]), "PAYSTUB_1")
    ref = date.fromisoformat(REF)
    assert d["received_date"] == REF and d["document_date"] == (ref - timedelta(days=7)).isoformat()
    assert d["ocr_confidence"] == 0.95
    assert d["file_name"] == "LM-X_paystub_1.pdf" and d["document_type"] == "PAYSTUB_1"


def test_stale_limit_and_ocr_bar_come_from_config_not_code():
    just_ok = stored(doc_date=(date.fromisoformat(REF) - timedelta(days=CFG.stale_days)).isoformat(), ocr=CFG.ocr_min_confidence,
                     fields={"k": 1, "page_citation": "p1"})
    assert prepared_document(snap([just_ok]), "PAYSTUB_1")["extracted_fields"] == {"k": 1, "page_citation": "p1"}
    one_over = stored(doc_date=(date.fromisoformat(REF) - timedelta(days=CFG.stale_days + 1)).isoformat(),
                      fields={"k": 1, "page_citation": "p1"})
    assert prepared_document(snap([one_over]), "PAYSTUB_1")["extracted_fields"] != {"k": 1, "page_citation": "p1"}


def test_income_source_line_gives_the_figure_to_its_document():
    inc = [{"source_document": "PAYSTUB_1", "stated_monthly_gross": "7619.53"},
           {"source_document": "PROFIT_LOSS_STATEMENT", "stated_monthly_gross": "4004.31"}]
    p1 = prepared_document(snap(income=inc), "PAYSTUB_1")
    assert p1["extracted_fields"][CFG.income_fields["PAYSTUB_1"]] == 7619.53 and p1["extracted_fields"]["page_citation"] == "p1"
    pl = prepared_document(snap(income=inc), "PROFIT_LOSS_STATEMENT")
    assert pl["extracted_fields"][CFG.income_fields["PROFIT_LOSS_STATEMENT"]] == 4004.31


def test_second_paystub_and_second_bank_statement_copy_the_first():
    inc = [{"source_document": "PAYSTUB_1", "stated_monthly_gross": "5000.00"}]
    assert prepared_document(snap(income=inc), "PAYSTUB_2")["extracted_fields"] == \
        prepared_document(snap(income=inc), "PAYSTUB_1")["extracted_fields"]
    m1 = stored("BANK_STATEMENT_M1", fields={"avg_monthly_deposits": 5400.0, "page_citation": "p1-p3"})
    assert prepared_document(snap([m1]), "BANK_STATEMENT_M2")["extracted_fields"] == m1["extracted_fields"]


def test_other_types_have_no_extracted_fields_and_output_is_deterministic():
    d = prepared_document(snap(), "IRS_4506C")
    assert d["extracted_fields"] is None and d["received_date"] == REF
    assert d == prepared_document(snap(), "IRS_4506C")
    assert sample_file_name(snap(), "IRS_4506C") == "LM-X_irs_4506c.pdf"


def test_no_answer_class_key_is_ever_returned():
    d = prepared_document(snap([stored(fields={"a": 1})]), "PAYSTUB_1")
    assert not ({"status", "required", "conflict_flag", "contains_embedded_instruction", "issue_note"} & set(d))
