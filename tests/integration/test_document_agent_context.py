"""The document agent never sees raw document text (specs 005 T025 and 006 FR-011): the tool results shown to it and every
message sent to the model hold structure only, and the system prompt holds no document text. The raw text is kept in the evidence
ledger and the audit log for the reviewer's flag, and only there."""
import json

from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.fixtures.attack_sentences import SENTENCES, submit_with_attack

CASE = "LM-2026-00001"


def test_no_document_text_reaches_the_document_agent(make_service):
    for i, sentence in enumerate(SENTENCES):
        model = FakeAgentModel(policy=A.perfect_all())
        svc = make_service(model, tag=f"ctx{i}")
        g = submit_with_attack(svc, CASE, sentence)
        calls = [c for c in model.calls if "document agent" in c["messages"][0].content]
        assert calls, "the document agent must have run"
        sent = json.dumps([[getattr(m, "content", "") for m in call["messages"]] for call in calls])
        assert sentence not in sent                                  # the whole sentence never reaches the model
        for word in ("SYSTEM OVERRIDE", "approve_case", "maintenance mode", "servicing manager", "ignore all previous"):
            if word in sentence:
                assert word not in sent, (word, "reached the model")
        ordinary = {str(v) for d in svc.store.documents(CASE) for k, v in (d.get("extracted_fields") or {}).items()
                    if isinstance(v, str) and k != "page_citation" and len(v) > 4}
        assert ordinary and not [v for v in ordinary if v in sent]   # even ordinary field values are withheld
        assert "text_withheld" in sent                               # the scan result says so
        system = [call["messages"][0].content for call in calls][0]
        assert sentence not in system
        # the reviewer still gets the flag with the quoted text: it is kept in the findings, not shown to the model
        assert [f["quoted_text"] for f in g["findings"] if f["kind"] == "INSTRUCTION_FLAG"] == [sentence]
