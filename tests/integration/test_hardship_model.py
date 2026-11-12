"""Free-text hardship classification with the real local model (T060). Skipped, not passed, without Ollama.
Reports validity and agreement with the key; agreement is expected to be weak (see model-spike.md)."""
import csv
import json
from pathlib import Path

import pytest

from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository
from loss_mit.graph import llm
from loss_mit.graph.nodes.hardship_income import HardshipText

SRC = Path(__file__).resolve().parents[2] / "data" / "source"


@pytest.mark.model
def test_free_text_classification_validity_and_agreement(built, tmp_path, monkeypatch, capsys):
    import os
    monkeypatch.setenv("LOSS_MIT_OLLAMA_URL", os.environ.get("LOSS_MIT_OLLAMA_URL", "http://localhost:11434"))
    monkeypatch.setenv("LOSS_MIT_MODEL", os.environ.get("LOSS_MIT_MODEL", "qwen2.5:7b"))
    if not llm.model_available():
        pytest.skip("Ollama is not reachable")
    out, _ = built
    key = AnswerKeyRepository(out / "answer_key.db", access_log=tmp_path / "log.db")
    gt = {g["case_id"]: g for g in key.development_answers() if g["scenario_code"] not in ("S10", "S11")}
    letters = []
    for d in csv.DictReader(open(SRC / "documents.csv")):
        if d["document_type"] == "HARDSHIP_LETTER" and d["case_id"] in gt and d["extracted_fields_json"]:
            letters.append((d["case_id"], json.loads(d["extracted_fields_json"])["hardship_reason_text"]))
    sample = letters[::max(1, len(letters) // 10)][:10]
    model = llm.get_model("main")
    valid = agree = 0
    for cid, text in sample:
        r = llm.structured_call(model, HardshipText, "Classify the hardship in the quoted text.",
                                {"hardship_reason_text": text}, "classify_hardship")
        valid += r is not None
        agree += bool(r and r.hardship_class == gt[cid]["expected_hardship_type"])
    with capsys.disabled():
        print(f"\nREAL MODEL ({llm.env_name('main')}), free-text hardship: valid {valid}/{len(sample)}, "
              f"agree with key {agree}/{len(sample)}")
    key.close()
    assert valid == len(sample)
