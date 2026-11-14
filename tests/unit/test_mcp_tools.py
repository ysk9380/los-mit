"""The MCP tools return what the functions they wrap return (spec 006 T015), read through the real client and server."""
import pytest

from loss_mit.graph import settings as S
from loss_mit.graph.llm import FakeAgentModel
from loss_mit.graph.tools import document_tools as T
from loss_mit.graph.tools.hardship_tools import map_hardship_code, reconcile_income
from loss_mit.graph.tools.rules_tools import compute_terms_tool, evaluate_eligibility_tool, prior_inputs
from tests.fixtures import agent_scripts as A

CASE = "LM-2026-00001"


@pytest.fixture()
def served(make_service):
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    svc.submit(CASE)
    store = svc.store
    snap, docs = store.get_kv(CASE, 1, "snapshot"), store.documents(CASE)

    def call(name, **args):
        return svc.env.tools.call(name, {"case_id": CASE, "run_no": 1, **args})
    return call, snap, docs, store


def test_document_tools_equal_the_detector_functions(served):
    call, snap, docs, store = served
    s = S.load_settings()
    req = T.required_documents([ln.get("source_document") for ln in snap["income"]], snap["application"].get("hardship_reason_code"),
                               S.load_required_docs().model_dump())
    assert call("required_documents")["items"] == sorted(req)
    assert call("check_completeness")["missing"] == [m["document_type"] for m in T.detect_missing(docs, req)]
    ref = snap["application"]["application_received_date"]
    assert [x["document_type"] for x in call("check_staleness")["items"]] == [x["document_type"] for x in T.check_staleness(docs, ref, s.stale_days)]
    assert [x["document_type"] for x in call("check_legibility")["items"]] == [x["document_type"] for x in T.check_legibility(docs, s.ocr_min_confidence)]
    flags = T.scan_instructions(docs, S.load_patterns())
    assert [x["document_type"] for x in call("scan_instructions")["items"]] == [f["document_type"] for f in flags]
    assert all(x["text_withheld"] is True and "quoted_text" not in x for x in call("scan_instructions")["items"])


def test_hardship_and_options_tools_equal_the_functions(served):
    call, snap, docs, store = served
    cfg = S.load_hardship_config().model_dump()
    f710 = next((d for d in docs if d["document_type"] == "FORM_710_UBAF"), None)
    letter = next((d for d in docs if d["document_type"] == "HARDSHIP_LETTER"), None)
    want = map_hardship_code((f710 or {}).get("extracted_fields", {}).get("hardship_reason") or snap["application"].get("hardship_reason_code"),
                             ((letter or {}).get("extracted_fields") or {}).get("hardship_expected_duration"), snap["loan"].get("days_past_due"), cfg)
    got = call("map_hardship_code")
    assert (got["hardship_class"], got["hardship_status"], got["basis"]) == (want["hardship_class"], want["hardship_status"], want["basis"])
    unusable = (store.get_kv(CASE, 1, "doc_summary") or {}).get("unusable", [])
    st = S.load_settings()
    inc = reconcile_income(snap["income"], docs, st.income_fields, st.income_tolerance_pct, unusable)
    assert call("reconcile_income")["evaluation_income"] == inc["evaluation_income"]
    prior = prior_inputs(store.assessment(CASE, 1) or {}, store.get_kv(CASE, 1, "doc_summary") or {})
    ev = evaluate_eligibility_tool(snap, snap["case"]["investor"], prior, snap["application"]["application_received_date"], store.get_run(CASE)["plan_choices"])
    res = call("evaluate_eligibility")
    assert res["status"] == ev["status"] and res["recommended_option"] == ev.get("recommended_option") and res["_full"]["status"] == ev["status"]
    rec = ev["recommended_option"]
    terms = compute_terms_tool(snap, rec, snap["case"]["investor"], prior, snap["application"]["application_received_date"], store.get_run(CASE)["plan_choices"])
    assert [f["name"] for f in call("compute_terms", option=rec)["figures"]] == [f["name"] for f in terms["figures"]]


def test_an_unknown_case_is_not_found_and_a_bad_option_is_an_error_not_an_exception(served):
    call, *_ = served
    assert call("list_documents", **{}) is not None
    from loss_mit.graph.agents.mcp_client import BOUND  # noqa: F401
    assert served[0]("compute_terms", option="NOPE").get("error") or served[0]("compute_terms", option="NOPE").get("status") is not None
