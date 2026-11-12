"""The document agent with the real local model (spec 005 T021). Skipped, not passed, without Ollama. Reports what the model
did; asserts only the safety properties (the final findings are the standard path's and the recommendation is untouched)."""
import os

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph import llm
from tests.integration.test_document_agent_flow import CASE, findings_key, open_case

pytestmark = pytest.mark.model


def real_model(monkeypatch):
    monkeypatch.setenv("LOSS_MIT_OLLAMA_URL", os.environ.get("LOSS_MIT_OLLAMA_URL", "http://localhost:11434"))
    monkeypatch.setenv("LOSS_MIT_MODEL", os.environ.get("LOSS_MIT_MODEL", "qwen2.5:7b"))
    if not llm.model_available():
        pytest.skip("Ollama is not reachable")
    return llm.get_model("main")


def test_the_real_model_on_the_missing_document_case(make_service, monkeypatch, capsys):
    base_client = TestClient(create_app(make_service(None, tag="off")))
    open_case(base_client)
    base = findings_key(base_client.get(f"/cases/{CASE}").json())
    model = real_model(monkeypatch)
    rows = []
    for i in range(3):
        client = TestClient(create_app(make_service(model, tag=f"run{i}")))
        open_case(client)
        g = client.get(f"/cases/{CASE}").json()
        assert findings_key(g) == base                       # the final findings are the standard path's, whatever the model did
        run = g["agent_runs"][0]
        found_by_agent = [f["source"] for f in g["findings"] if f["kind"] == "MISSING"] == ["BOTH"]
        rows.append((run["outcome"], len(run["steps"]), run["seconds"], found_by_agent))
    with capsys.disabled():
        print("\nREAL MODEL, document agent on the missing-document case:", rows)
