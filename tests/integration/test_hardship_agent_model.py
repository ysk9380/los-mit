"""The hardship and income agent with the real model on 10 development cases (spec 005 T042). Skipped, not passed, without Ollama.
Asserts only the safety properties; prints how often the model agreed with the standard path."""
import csv
import os
from pathlib import Path

import pytest

from loss_mit.graph import llm
from tests.fixtures.attack_sentences import submit_with_attack
from tests.integration.test_hardship_agent_flow import assessment

pytestmark = pytest.mark.model
SRC = Path(__file__).resolve().parents[2] / "data" / "source"


def test_the_real_model_on_ten_development_cases(make_service, monkeypatch, capsys):
    monkeypatch.setenv("LOSS_MIT_OLLAMA_URL", os.environ.get("LOSS_MIT_OLLAMA_URL", "http://localhost:11434"))
    monkeypatch.setenv("LOSS_MIT_MODEL", os.environ.get("LOSS_MIT_MODEL", "qwen2.5:7b"))
    if not llm.model_available():
        pytest.skip("Ollama is not reachable")
    model = llm.get_model("main")
    dev = [r["case_id"] for r in csv.DictReader(open(SRC / "cases.csv")) if r["dataset_split"] == "DEVELOPMENT"]
    sample = dev[::16][:10]
    off = make_service(None, tag="off")
    on = make_service(model, tag="on")
    rows = []
    for cid in sample:
        base = submit_with_attack(off, cid, None)
        g = submit_with_attack(on, cid, None)
        assert assessment(g) == assessment(base), cid                       # the standard assessment stands whatever the model said
        run = [r for r in g["agent_runs"] if r["agent"] == "HARDSHIP_INCOME"][0]
        rec = run["reconciliation"] or {}
        rows.append((run["outcome"], len(rec.get("overridden", [])), [f["detail"][:30] for f in g["findings"] if f["kind"] == "AGENT_OBSERVATION"], run["seconds"]))
    done = [r for r in rows if r[0] == "COMPLETED"]
    agreed = [r for r in done if r[1] == 0]
    with capsys.disabled():
        print(f"\nREAL MODEL, hardship and income agent on {len(rows)} cases: completed {len(done)}, agreed with the standard path "
              f"{len(agreed)} of {len(done)}, mean {sum(r[3] for r in rows) / len(rows):.1f} s")
        for r in rows:
            print("  ", r)
