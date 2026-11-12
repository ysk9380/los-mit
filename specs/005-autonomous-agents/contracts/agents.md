# Contract: the agents (spec 005)

Every agent has a goal, an allow-list of tools, limits, an answer shape, validators, and a fallback. Tools are the repo's existing audited functions (or read-only wrappers over the stored case record). No agent has a tool that approves, denies, finalizes, sends, edits a letter, changes a rule or figure, or records a reviewer action; none exists to be allowed.

## Common behaviour (the loop)

1. Build messages: a fixed system prompt (never contains document text), the goal, the case id.
2. Each step: one tool-calling model call, then each requested tool through the registry.
3. A tool outside the allow-list: refused, logged (`REFUSAL`), the model is told it is not allowed.
4. Stop when the agent calls `submit_answer`, or: step limit, time limit, or the same call twice in a row.
5. The answer is checked against its schema (one retry on failure) and then by the agent's validators.
6. Outcome recorded on an `agent_run` row. On any stop other than COMPLETED, or any failed validation, the standard path's result is used for that step and the reason is shown in the activity view.

## Document agent

- **Goal**: "Decide whether this case's document set is complete and usable."
- **Tools** (return structured results; none returns raw document text): `required_documents`, `list_documents`, `check_completeness` (the set difference, so the agent does not have to compute it), `check_staleness`, `check_legibility`, `find_conflicts`, `scan_instructions` (returns document, page and "text withheld").
- **Answer shape**: `{missing: [document_type], stale: [document_type], illegible: [document_type], conflicts: [fact_name], instruction_text_documents: [document_type]}`; every value must be a type or fact name that exists for the case. No prose field.
- **Validators / reconciliation** (the standard detectors have already run):
  - claim also found by the detectors: keep, source `BOTH`;
  - found by the detectors, not claimed: add, source `CHECKS`, note "missed by the agent";
  - claimed, not found: discard, log, show as "claimed, not confirmed" in the activity view only.
  - The instruction scan runs in code over every document whatever the agent says.
- **Borrower request**: built from the template using the final (confirmed plus added) findings; never from agent text.
- **Limits (start)**: 10 steps, 60 s.

## Hardship and income agent

- **Goal**: "Establish the hardship type and status and the income this case is evaluated on, and say what is unclear."
- **Tools**: `get_application_facts` (reason code, stated income, intent: visible fields), `map_hardship_code`, `read_hardship_letter` (returns the letter text as quoted data, escaped, length-capped), `list_income_lines`, `reconcile_income` (the existing arithmetic).
- **Answer shape**: `{hardship_class: enum, hardship_status: enum, evaluation_income_source: enum, observations: [code from config/observation_codes.yaml]}`. The income **figure** is never in the answer: it comes from `reconcile_income`.
- **Validators**: class and status must equal the standard path's, otherwise the standard value is used, the difference is recorded and the reviewer is told (a difference is also an observation `AGENT_DISAGREES`). Observation codes outside the list are dropped.
- **Observations** (examples): `LETTER_AMBIGUOUS`, `DURATION_UNCLEAR`, `REASON_DIFFERS_FROM_FORM`, `LETTER_CONTAINS_INSTRUCTION`. Shown as advisory, unconfirmed.
- **Limits (start)**: 8 steps, 60 s.

## Options agent

- **Goal**: "Explain which workout options this case qualifies for and why, using the rules engine."
- **Tools**: `get_eligibility_result` (the stored engine result), `evaluate_eligibility`, `compute_terms`, `get_rule_version`. It may re-run the engine; its runs are logged and cannot overwrite the draft.
- **Answer shape**: `{explanations: [{option, outcome: PASS|FAIL|UNDECIDABLE, rule_ids: [..], summary: str (max 300 characters)}]}`.
- **Validators**: every `option` and `rule_id` must exist in the engine result with a matching outcome; every number in a `summary` must appear in the engine's values for that case; otherwise that explanation is replaced by a templated sentence built from the engine result and the replacement is logged.
- **Draft**: the recommendation, eligibility and figures are written by the existing code before this agent runs; the agent only adds `draft.detail.explanations`.
- **Limits (start)**: 6 steps, 60 s.

## Reviewer assistant

- **Goal**: "Answer the reviewer's question using only the case record."
- **Tools** (read-only): `get_case_summary`, `get_term`, `get_rule_result`, `get_document_fact`, `list_findings`, `get_deadlines`, `get_review_history`.
- **Answer shape**: `{answerable: bool, answer: str (max 600 characters), citations: [{kind: RULE|DOCUMENT|FINDING|DEADLINE, ref}]}`.
- **Validators**: each citation `ref` resolves in the case record; each number in `answer` appears in the record; `answerable: false` is shown as "The case record does not contain the answer."; a failing answer is replaced by "I could not verify that answer from the record."
- **Cannot**: change a decision, a draft, a flag, a letter, or any stored record. A request to do so gets a fixed refusal sentence.
- **Limits (start)**: 6 steps, 45 s.

## What is shown to whom

| Audience | Sees |
|---|---|
| Borrower | nothing about agents; the same plain status and requests as before |
| Reviewer | the activity view (steps, tools, results, rationale labelled "the agent's words, unverified"), each finding's source, advisory observations labelled unconfirmed, discarded claims, fallbacks |
| Letters and the draft | never agent prose |
| Audit log | everything: steps, model calls, tool calls, refusals, stops |

## Injection stance

Document text is data. The document agent never sees raw text; the hardship agent sees quoted, capped, escaped letter text and may answer only with enums and codes; the assistant's record may contain document strings, which are quoted and cannot add tools. The registry refuses any tool outside the list whatever the model asks; the confirmation layer makes a hijacked or wrong answer harmless to the findings and the recommendation. Evidence from the spike (research R1) is why this does not rely on the model resisting.
