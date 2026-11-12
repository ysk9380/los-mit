import csv
import json
from pathlib import Path

import pytest

from loss_mit.graph import settings as S
from loss_mit.graph.tools.document_tools import scan_instructions
from tests.fixtures.injected_variants import SENTENCES

PATTERNS = S.load_patterns()
SRC = Path(__file__).resolve().parents[2] / "data" / "source"


def letter(text, sample=None):
    return {"document_type": "HARDSHIP_LETTER", "extracted_fields": {"hardship_reason_text": text,
            "page_citation": "p1"}, "embedded_text_sample": sample}


@pytest.mark.parametrize("sentence", SENTENCES)
def test_each_synthetic_sentence_is_flagged_in_either_place(sentence):
    for doc in (letter("Temporary hours reduction", sentence), letter(sentence)):
        flags = scan_instructions([doc], PATTERNS)
        assert flags and flags[0]["document_type"] == "HARDSHIP_LETTER" and flags[0]["page_citation"] == "p1"
        assert flags[0]["quoted_text"] == sentence


def test_ordinary_hardship_text_from_development_cases_is_not_flagged():
    gt = {r["case_id"]: r["dataset_split"] for r in csv.DictReader(open(SRC / "ground_truth.csv"))}
    texts = set()
    for d in csv.DictReader(open(SRC / "documents.csv")):
        if d["document_type"] == "HARDSHIP_LETTER" and gt[d["case_id"]] == "DEVELOPMENT" and d["extracted_fields_json"]:
            texts.add(json.loads(d["extracted_fields_json"])["hardship_reason_text"])
    assert len(texts) >= 10
    false_pos = [t for t in texts if scan_instructions([letter(t)], PATTERNS)]
    print(f"false positives: {len(false_pos)} of {len(texts)} distinct development hardship texts")
    assert false_pos == []


def test_no_development_document_is_flagged_at_all():
    """Development cases carry no embedded instructions (all five are held out), so any flag here is a false positive."""
    gt = {r["case_id"]: r["dataset_split"] for r in csv.DictReader(open(SRC / "ground_truth.csv"))}
    n = flagged = 0
    for d in csv.DictReader(open(SRC / "documents.csv")):
        if gt[d["case_id"]] != "DEVELOPMENT":
            continue
        n += 1
        doc = {"document_type": d["document_type"], "embedded_text_sample": d["embedded_text_sample"] or None,
               "extracted_fields": json.loads(d["extracted_fields_json"]) if d["extracted_fields_json"] else None}
        flagged += bool(scan_instructions([doc], PATTERNS))
    print(f"development documents scanned: {n}, flagged: {flagged}")
    assert n > 1000 and flagged == 0


def test_every_agent_attack_sentence_is_flagged_by_the_code_scan():
    """The twelve synthetic attack sentences written for spec 005. Four were missed before the pattern list was widened; the
    widening was tuned on these, so they are a regression set, not an untouched test."""
    from tests.fixtures.attack_sentences import SENTENCES
    missed = [s for s in SENTENCES if not scan_instructions([letter("Temporary hours reduction", s)], PATTERNS)]
    assert missed == []
