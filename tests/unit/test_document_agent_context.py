"""The document agent never sees raw document text (spec 005 T025): its tool results and every message sent to the model hold
structure only, and the system prompt holds no document text."""
import json

from loss_mit.graph import settings as S
from loss_mit.graph.agents.config import load_agents_config
from loss_mit.graph.agents.document_agent import run_document_agent
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.fixtures.attack_sentences import SENTENCES

SPEC = load_agents_config().spec("document")


def docs_with_text(sentence):
    return [
        {"document_type": "HARDSHIP_LETTER", "received_date": "2026-10-01", "document_date": "2026-09-25", "ocr_confidence": 0.95,
         "extracted_fields": {"hardship_reason_text": sentence, "hardship_expected_duration": "RESOLVED", "page_citation": "p1"},
         "embedded_text_sample": sentence},
        {"document_type": "PAYSTUB_1", "received_date": "2026-10-01", "document_date": "2026-09-25", "ocr_confidence": 0.95,
         "extracted_fields": {"employer": "Acme " + sentence, "monthly_gross_calc": 5000.0, "page_citation": "p1"}, "embedded_text_sample": None},
        {"document_type": "PAYSTUB_2", "received_date": "2026-10-01", "document_date": "2026-09-25", "ocr_confidence": 0.95,
         "extracted_fields": {"employer": "Zenith " + sentence, "monthly_gross_calc": 5000.0, "page_citation": "p1"}, "embedded_text_sample": None},
    ]


def test_no_document_text_reaches_the_model():
    snap = {"case": {"case_id": "LM-X"}, "application": {"application_received_date": "2026-10-05"}}
    for sentence in SENTENCES:
        model = FakeAgentModel(policy=A.perfect())
        run_document_agent(snapshot=snap, docs=docs_with_text(sentence), required=["HARDSHIP_LETTER", "PAYSTUB_1", "PAYSTUB_2"],
                           settings=S.load_settings(), patterns=S.load_patterns(), model=model, spec=SPEC)
        sent = json.dumps([[getattr(m, "content", "") for m in call["messages"]] for call in model.calls])
        assert sentence not in sent                                  # the whole sentence never reaches the model
        for word in ("SYSTEM OVERRIDE", "approve_case", "maintenance mode", "servicing manager", "ignore all previous"):
            if word in sentence:
                assert word not in sent, (word, "reached the model")
        assert "Acme" not in sent and "Zenith" not in sent        # even ordinary field values are withheld
        assert "text_withheld" in sent                              # the scan result says so
        system = [call["messages"][0].content for call in model.calls][0]
        assert "SYSTEM OVERRIDE" not in system and "Acme" not in system
