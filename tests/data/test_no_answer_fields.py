from loss_mit.data import models
from loss_mit.data.reads import get_case_snapshot

FORBIDDEN = {"hardship_type", "hardship_status", "status", "flags", "contains_embedded_instruction",
             "conflict_flag", "issue_note", "scenario_code", "synthetic_cohort", "required",
             "missing_document_types", "reconciliation_status"}


def test_no_model_field_is_an_answer_column():
    assert models.answer_fields_in_models() == set()


def test_no_forbidden_names_anywhere_in_a_snapshot(built_env):
    s = get_case_snapshot("LM-2026-00001")

    def names(obj):
        out = set()
        if hasattr(type(obj), "model_fields"):
            for k in type(obj).model_fields:
                out.add(k)
                out |= names(getattr(obj, k))
        elif isinstance(obj, list):
            for x in obj:
                out |= names(x)
        return out

    assert names(s) & FORBIDDEN == set()
