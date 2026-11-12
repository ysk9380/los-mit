"""The options agent with the real model on 10 development cases (spec 005 T048). Skipped, not passed, without Ollama.
Asserts only the safety properties (the draft is the standard draft; every kept explanation matches the engine) and prints how
often the model's explanations were kept versus replaced."""
import csv
import os
from pathlib import Path

import pytest

from loss_mit.graph import llm
from tests.fixtures.attack_sentences import submit_with_attack
from tests.integration.test_options_agent_flow import core

pytestmark = pytest.mark.model
SRC = Path(__file__).resolve().parents[2] / "data" / "source"


def test_the_real_model_on_ten_development_cases(make_service, monkeypatch, capsys):
    monkeypatch.setenv("LOSS_MIT_OLLAMA_URL", os.environ.get("LOSS_MIT_OLLAMA_URL", "http://localhost:11434"))
    monkeypatch.setenv("LOSS_MIT_MODEL", os.environ.get("LOSS_MIT_MODEL", "qwen2.5:7b"))
    if not llm.model_available():
        pytest.skip("Ollama is not reachable")
    model = llm.get_model("main")
    dev = [r["case_id"] for r in csv.DictReader(open(SRC / "cases.csv")) if r["dataset_split"] == "DEVELOPMENT"]
    sample = [c for c in dev[::16][:10]]
    off, on = make_service(None, tag="off"), make_service(model, tag="on")
    rows = []
    for cid in sample:
        base = submit_with_attack(off, cid, None)
        g = submit_with_attack(on, cid, None)
        assert core(g) == core(base), cid
        run = [r for r in g["agent_runs"] if r["agent"] == "OPTIONS"]
        if not run:
            rows.append((cid, "no options agent run (nothing evaluated)", 0, 0, 0.0))
            continue
        exp = g["draft"]["detail"].get("explanations") or []
        rec = run[0]["reconciliation"] or {}
        rows.append((cid, run[0]["outcome"], sum(e["source"] == "AGENT" for e in exp), len(rec.get("replaced", [])), run[0]["seconds"]))
    done = [r for r in rows if r[1] == "COMPLETED"]
    with capsys.disabled():
        print(f"\nREAL MODEL, options agent on {len(rows)} cases: completed {len(done)}; explanations kept "
              f"{sum(r[2] for r in done)}, replaced {sum(r[3] for r in done)}; mean {sum(r[4] for r in rows) / len(rows):.1f} s")
        for r in rows:
            print("  ", r)
