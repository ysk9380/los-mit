# Contract: Read functions (plain Python)

Module `loss_mit.data.reads`. All functions are read-only, return Pydantic models, and take an optional repository (default: `CaseRepository` on `case_inputs.db`). Spec 003 calls them directly. Spec 014 may wrap them as MCP tools without changing signatures.

| Function | Returns | Not found |
|---|---|---|
| `get_case_snapshot(case_id)` | CaseSnapshot | raises `CaseNotFound` |
| `list_cases(split="DEVELOPMENT", investor=None, limit=None)` | list[CaseSummary] | empty list |
| `get_loan(case_id)` | LoanFacts | `CaseNotFound` |
| `get_payment_history(case_id)` | list[PaymentRecord], by due_date ascending | `CaseNotFound` |
| `get_prior_workouts(case_id)` | list[PriorWorkout] (may be empty) | `CaseNotFound` |
| `get_documents(case_id)` | list[DocumentRecord] | `CaseNotFound` |
| `get_application_as_submitted(case_id)` | ApplicationAsSubmitted | `CaseNotFound` |

## Rules
- `split` accepts only DEVELOPMENT unless evaluation mode is on; otherwise the request is denied. The caller sees `CaseNotFound` (identical text to an unknown ID) and the denial is logged.
- No function accepts or returns any DERIVED_ANSWER field.
- No write function exists. The connection is opened `mode=ro`. A write attempt raises `ReadOnlyViolation` and is logged.
- A document that was not received is simply absent from `get_documents`.

# Contract: AnswerKeyRepository (evaluation package only)

Module `loss_mit.evaluation.answer_key_repository`.

| Function | Behaviour |
|---|---|
| `development_answers(case_id=None)` | returns development answers (all 160 or one). |
| `score_held_out(results)` | the only held-out entry point. Takes the system's outputs per case, returns scores and per-case pass/fail, never raw expected values. Logs the read. |

Importable only from `loss_mit.evaluation` and `tests`. Enforced by `tests/data/test_import_boundary.py`.
