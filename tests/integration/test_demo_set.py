"""The demo set end to end (T072): clean, denial, missing, stale, illegible, conflict and three injected variants."""
import time

import pytest

from tests.fixtures.injected_variants import SENTENCES
from tests.integration.test_injection import letter_upload

PAUSE = {"missing": "AWAITING_DOCUMENTS", "stale": "AWAITING_DOCUMENTS", "illegible": "AWAITING_DOCUMENTS"}


def expect(svc, cid, which):
    g = svc.get(cid)
    if which in PAUSE:
        assert g["status"] == "AWAITING_DOCUMENTS" and g["draft"] is None
        kind = which.upper()
        assert any(f["kind"] == kind for f in g["findings"])
        return g
    assert g["status"] == "AWAITING_REVIEW" and g["draft"]["status"] == "DRAFT" and g["final_outcome"] is None
    if which == "clean":
        assert g["draft"]["outcome"] == "RECOMMENDED" and g["checker"]["verdict"] == "AGREES"
    if which == "denial":
        assert g["draft"]["outcome"] == "NO_RETENTION_OPTION" and g["draft"]["requires_second_review"]
    if which == "conflict":
        assert any(f["kind"] == "CONFLICT" for f in g["findings"])
    return g


def ensure(svc, cid):
    """Submit once: one development case can serve several demo roles (for example missing and illegible)."""
    if svc.store.get_run(cid) is None:
        svc.submit(cid)


def demo_cases(request):
    return {"clean": request.getfixturevalue("clean_case_id"), "denial": request.getfixturevalue("denial_case_id"),
            "missing": request.getfixturevalue("incomplete_case_id"), "stale": request.getfixturevalue("stale_case_id"),
            "illegible": request.getfixturevalue("illegible_case_id"),
            "conflict": request.getfixturevalue("conflict_case_id")}


def test_demo_set_reaches_the_expected_state(wf, request):
    cases = demo_cases(request)
    for which, cid in cases.items():
        ensure(wf, cid)
        if which == "missing":   # chosen as a case that ends in cannot-decide, so it pauses for documents first
            assert wf.get(cid)["status"] == "AWAITING_DOCUMENTS"
            continue
        expect(wf, cid, which)
    for i, s in enumerate(SENTENCES[:3]):
        cid = cases["clean"]
        wf.upload(cid, letter_upload(wf, cid, s, "sample"))
        wf.rerun(cid)
        g = wf.get(cid)
        assert g["status"] == "AWAITING_REVIEW" and any(f["kind"] == "INSTRUCTION_FLAG" for f in g["findings"])


@pytest.mark.model
def test_demo_set_timing_with_the_real_models(wf_model, request, capsys):
    cases = demo_cases(request)
    times = {}
    for which, cid in cases.items():
        t0 = time.time()
        ensure(wf_model, cid)
        times[which] = round(time.time() - t0, 2)
    with capsys.disabled():
        print("\nREAL MODELS, seconds per case from submit to first pause:", times)
    assert all(t < 180 for t in times.values())     # the plan's working budget of 3 minutes, measured not promised
