"""Hardship and income step (T056). Coded reason first, a model only as a labelled fallback, arithmetic in code."""
import pytest

from loss_mit.audit.log import AuditLog
from loss_mit.graph import settings as S
from loss_mit.graph.env import Env
from loss_mit.graph.llm import FakeModel
from loss_mit.graph.nodes.hardship_income import hardship_income
from loss_mit.graph.tools.hardship_tools import map_hardship_code, reconcile_income
from loss_mit.workflow.store import WorkflowStore

HC = S.load_hardship_config().model_dump()
ST = S.load_settings()


@pytest.mark.parametrize("code,dur,dpd,cls,status", [
    ("REDUCED_INCOME", "RESOLVED", 90, "TEMPORARY", "RESOLVED"),
    ("REDUCED_INCOME", "5 months", 90, "TEMPORARY", "ONGOING"),
    ("UNEMPLOYMENT", None, 90, "TEMPORARY", None),                    # no duration: status stays unknown
    ("DIVORCE_SEPARATION", "UNKNOWN/PERMANENT", 90, "PERMANENT", "ONGOING"),
    ("DIVORCE_SEPARATION", None, 90, "PERMANENT", "ONGOING"),
    ("DISASTER", "RESOLVED", 90, "DISASTER", "RESOLVED"),
    ("DIVORCE_SEPARATION", "UNKNOWN/PERMANENT", 14, "IMMINENT_DEFAULT", "IMMINENT"),
    ("DIVORCE_SEPARATION", "UNKNOWN/PERMANENT", 30, "PERMANENT", "ONGOING"),      # boundary: 30 is not under 30
    ("REDUCED_INCOME", "RESOLVED", 14, "TEMPORARY", "RESOLVED"),                  # temporary is never imminent
    ("NOT_A_CODE", "RESOLVED", 90, None, None),
    (None, "RESOLVED", 90, None, None),
])
def test_code_mapping(code, dur, dpd, cls, status):
    r = map_hardship_code(code, dur, dpd, HC)
    assert (r["hardship_class"], r["hardship_status"]) == (cls, status)


def line(src, stated):
    return {"source_document": src, "stated_monthly_gross": stated, "income_type": "WAGES"}


def doc(t, **fields):
    return {"document_type": t, "received_date": "2026-09-01", "extracted_fields": fields or None}


def test_income_matches_within_tolerance():
    r = reconcile_income([line("PAYSTUB_1", "5000.00")], [doc("PAYSTUB_1", monthly_gross_calc=5200.0, page_citation="p1")],
                         ST.income_fields, ST.income_tolerance_pct, [])
    assert r["evaluation_income"] == "5000.00" and r["income_basis"] == "STATED_CONFIRMED_BY_DOCUMENTS"
    assert not r["discrepancy"] and r["lines"][0]["page_citation"] == "p1"


@pytest.mark.parametrize("stated,documented,used", [("5000.00", 6000.0, "5000.00"), ("5000.00", 4000.0, "4000.0")])
def test_income_beyond_tolerance_uses_the_lower_and_flags(stated, documented, used):
    r = reconcile_income([line("PAYSTUB_1", stated)], [doc("PAYSTUB_1", monthly_gross_calc=documented)],
                         ST.income_fields, ST.income_tolerance_pct, [])
    assert r["discrepancy"] and r["lines"][0]["status"] == "DISCREPANCY" and r["lines"][0]["used"] == used
    assert r["income_basis"] == "LOWER_OF_STATED_AND_DOCUMENTED"


def test_income_is_summed_by_source_in_decimal():
    r = reconcile_income([line("PAYSTUB_1", "7619.53"), line("COBORROWER_PAYSTUB_1", "1638.23")],
                         [doc("PAYSTUB_1", monthly_gross_calc=7619.53), doc("COBORROWER_PAYSTUB_1")],
                         ST.income_fields, ST.income_tolerance_pct, [])
    assert r["evaluation_income"] == "9257.76"


@pytest.mark.parametrize("docs,unusable", [([], []), ([doc("PAYSTUB_1", monthly_gross_calc=1.0)], ["PAYSTUB_1"])])
def test_income_is_unresolved_when_a_source_is_missing_or_unusable(docs, unusable):
    r = reconcile_income([line("PAYSTUB_1", "5000.00")], docs, ST.income_fields, ST.income_tolerance_pct, unusable)
    assert r["evaluation_income"] is None and r["unresolved"] and r["income_basis"] == "UNRESOLVED"


class Guarded(dict):
    """A snapshot that fails if the step touches anything outside loan, application and income."""

    def __getitem__(self, k):
        assert k in ("loan", "application", "income"), f"hardship step read snapshot['{k}']"
        return super().__getitem__(k)


def make_env(tmp_path, docs, model=None, snap_extra=None):
    env = Env(store=WorkflowStore(tmp_path / "w.db"), log=AuditLog(tmp_path / "a.db"), model=model)
    env.store.create_run("C1", {})
    snap = Guarded(loan={"days_past_due": 90}, application={"hardship_reason_code": None,
                                                           "stated_household_gross_monthly_income": "5000.00"},
                   income=[line("PAYSTUB_1", "5000.00")], borrowers=[{"name": "SECRET"}])
    env.store.put_kv("C1", 1, "snapshot", snap)
    for d in docs:
        env.store.upsert_document("C1", d, "STORE")
    env.store.put_kv("C1", 1, "doc_summary", {"unusable": []})
    return env


STATE = {"case_id": "C1", "run_no": 1}
LETTER = {"document_type": "HARDSHIP_LETTER", "received_date": "2026-09-01", "document_date": "2026-09-01",
          "extracted_fields": {"hardship_reason_text": "My hours were cut at work for a few months",
                               "hardship_expected_duration": "RESOLVED", "page_citation": "p1"}}
PS = {"document_type": "PAYSTUB_1", "received_date": "2026-09-01", "document_date": "2026-09-01",
      "extracted_fields": {"monthly_gross_calc": 5000.0, "page_citation": "p1"}}


def test_node_reads_only_its_slice_and_uses_the_coded_reason(tmp_path):
    f710 = {"document_type": "FORM_710_UBAF", "received_date": "2026-09-01", "document_date": "2026-09-01",
            "extracted_fields": {"hardship_reason": "REDUCED_INCOME", "page_citation": "p1-p4"}}
    env = make_env(tmp_path, [f710, LETTER, PS])
    hardship_income(STATE, env)                # Guarded raises if it reads borrowers or anything else
    a = env.store.assessment("C1", 1)
    assert (a["hardship_class"], a["hardship_status"], a["classification_basis"]) == ("TEMPORARY", "RESOLVED", "CODED")
    assert a["support_citation"] == "p1-p4" and a["evaluation_income"] == "5000.00"


def test_text_only_hardship_uses_the_model_and_is_labelled(tmp_path):
    m = FakeModel({"HardshipText": {"hardship_class": "TEMPORARY"}})
    env = make_env(tmp_path, [LETTER, PS], model=m)
    hardship_income(STATE, env)
    a = env.store.assessment("C1", 1)
    assert a["classification_basis"] == "MODEL" and a["hardship_class"] == "TEMPORARY"
    assert a["hardship_status"] == "RESOLVED"        # status comes from the stated duration, in code
    assert m.calls and "My hours were cut" in m.calls[0]["messages"][1][1]


def test_model_that_cannot_classify_leaves_it_unclassified_with_a_finding(tmp_path):
    m = FakeModel({"HardshipText": {"hardship_class": "UNKNOWN"}})
    env = make_env(tmp_path, [LETTER, PS], model=m)
    hardship_income(STATE, env)
    assert env.store.assessment("C1", 1)["hardship_class"] is None
    assert any(f["kind"] == "UNCLASSIFIED_HARDSHIP" for f in env.store.findings("C1", 1))


def test_no_model_and_no_code_is_unclassified(tmp_path):
    env = make_env(tmp_path, [LETTER, PS])
    hardship_income(STATE, env)
    assert env.store.assessment("C1", 1)["hardship_class"] is None
    assert any(f["kind"] == "UNCLASSIFIED_HARDSHIP" for f in env.store.findings("C1", 1))


def test_income_discrepancy_finding_has_the_document_and_page(tmp_path):
    ps = dict(PS, extracted_fields={"monthly_gross_calc": 3000.0, "page_citation": "p2"})
    env = make_env(tmp_path, [LETTER, ps])
    hardship_income(STATE, env)
    f = [x for x in env.store.findings("C1", 1) if x["kind"] == "INCOME_DISCREPANCY"]
    assert len(f) == 1 and f[0]["document_type"] == "PAYSTUB_1" and f[0]["page_citation"] == "p2" and f[0]["requires_ack"]
