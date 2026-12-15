"""The execution graph page served by the API: built from the audit log of a real (scripted-agent) run."""
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app


def test_execution_page_shows_the_path_and_refuses_unknown_cases(wf):
    wf.submit("LM-2026-00001")
    client = TestClient(create_app(service=wf))
    r = client.get("/cases/LM-2026-00001/execution")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert "Case execution graph" in page and '"LM-2026-00001"' in page
    assert "class intake visited" in page and "flowchart TD" in page        # path drawn from the audit log
    assert client.get("/cases/LM-2026-99999/execution").status_code == 404
    assert "/cases/{case_id}/execution" not in client.get("/openapi.json").text   # a page, not part of the JSON API
