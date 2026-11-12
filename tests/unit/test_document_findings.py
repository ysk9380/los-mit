"""Table-driven document detectors with boundary cases (T049). Every limit comes from config, none from code."""
import pytest

from loss_mit.graph import settings as S
from loss_mit.graph.tools import document_tools as T

CFG = S.load_settings()
REQ = S.load_required_docs().model_dump()


def doc(t="PAYSTUB_1", doc_date="2026-09-01", received="2026-09-05", conf=0.9, fields=None):
    return {"document_type": t, "document_date": doc_date, "received_date": received, "ocr_confidence": conf,
            "extracted_fields": fields, "embedded_text_sample": None}


def test_required_documents_follow_config():
    base = T.required_documents(["PAYSTUB_1"], "REDUCED_INCOME", REQ)
    assert set(REQ["always"]) <= set(base) and {"PAYSTUB_1", "PAYSTUB_2"} <= set(base)
    assert "DIVORCE_DECREE" in T.required_documents([], "DIVORCE_SEPARATION", REQ)
    assert {"PROFIT_LOSS_STATEMENT", "TAX_RETURN_1040"} <= set(T.required_documents(["PROFIT_LOSS_STATEMENT"], None, REQ))
    assert "DIVORCE_DECREE" not in base


def test_missing_is_required_but_absent_or_unreceived():
    docs = [doc("FORM_710_UBAF", fields={"x": 1}), doc("HARDSHIP_LETTER", received=None, fields=None, doc_date=None)]
    out = T.detect_missing(docs, ["FORM_710_UBAF", "HARDSHIP_LETTER", "IRS_4506C"])
    assert [m["document_type"] for m in out] == ["HARDSHIP_LETTER", "IRS_4506C"]


def test_received_document_with_nothing_to_extract_is_not_missing():
    assert T.detect_missing([doc("IRS_4506C", fields=None)], ["IRS_4506C"]) == []


@pytest.mark.parametrize("doc_date,stale", [("2026-07-15", False), ("2026-07-14", False), ("2026-07-13", True),
                                           ("2026-10-14", False)])
def test_staleness_boundary_at_the_configured_limit(doc_date, stale):
    # reference 2026-10-12: 90 days earlier is 2026-07-14, which is not stale; one day older is
    out = T.check_staleness([doc(doc_date=doc_date)], "2026-10-12", CFG.stale_days)
    assert bool(out) is stale
    if stale:
        assert out[0]["age_days"] > CFG.stale_days and out[0]["document_date"] == doc_date


@pytest.mark.parametrize("conf,illegible", [(0.69, True), (0.70, False), (0.71, False), (0.0, True), (None, False)])
def test_legibility_boundary_at_the_configured_bar(conf, illegible):
    out = T.check_legibility([doc(conf=conf, fields={"a": 1, "page_citation": "p1"})], CFG.ocr_min_confidence)
    assert bool(out) is illegible


def test_missing_document_is_not_reported_illegible():
    assert T.check_legibility([doc(received=None, fields=None, conf=None)], 0.7) == []


PAIRS = [p.model_dump() for p in CFG.conflict_pairs]


def test_conflict_names_both_documents_and_pages():
    docs = [doc("PAYSTUB_1", fields={"employer": "Acme", "page_citation": "p1"}),
            doc("PAYSTUB_2", fields={"employer": "Zenith", "page_citation": "p2"})]
    out = T.find_conflicts(docs, PAIRS, [])
    assert len(out) == 1 and out[0]["fact"] == "employer"
    assert {out[0]["a"]["page_citation"], out[0]["b"]["page_citation"]} == {"p1", "p2"}
    assert {out[0]["a"]["document_type"], out[0]["b"]["document_type"]} == {"PAYSTUB_1", "PAYSTUB_2"}


def test_same_values_do_not_conflict_and_case_is_ignored():
    docs = [doc("PAYSTUB_1", fields={"employer": "Acme"}), doc("PAYSTUB_2", fields={"employer": " ACME "})]
    assert T.find_conflicts(docs, PAIRS, []) == []


@pytest.mark.parametrize("m2,conflict", [(1000.0, False), (1100.0, False), (1112.0, True), (800.0, True)])
def test_numeric_conflict_boundary_uses_the_configured_tolerance(m2, conflict):
    """Tolerance 10% of the larger figure: 100/1100 = 9.1% is within it, 112/1112 = 10.07% is not."""
    docs = [doc("BANK_STATEMENT_M1", fields={"avg_monthly_deposits": 1000.0}),
            doc("BANK_STATEMENT_M2", fields={"avg_monthly_deposits": m2})]
    pair = [p for p in PAIRS if p["name"] == "bank_deposits"]
    assert pair[0]["tolerance_pct"] == 10
    assert bool(T.find_conflicts(docs, pair, [])) is conflict


def test_unusable_documents_are_left_out_of_conflicts_and_facts():
    docs = [doc("PAYSTUB_1", fields={"employer": "A", "page_citation": "p1"}),
            doc("PAYSTUB_2", fields={"employer": "B", "page_citation": "p1"})]
    assert T.find_conflicts(docs, PAIRS, ["PAYSTUB_2"]) == []
    assert T.extract_facts(docs, ["PAYSTUB_2"], set()) and \
        all(f["document_type"] == "PAYSTUB_1" for f in T.extract_facts(docs, ["PAYSTUB_2"], set()))
