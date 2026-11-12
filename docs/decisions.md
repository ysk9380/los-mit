# Decisions: data store (spec 001)

## Two database files instead of one with permissions
SQLite has no per-table permissions. Separate files (`case_inputs.db`, `answer_key.db`) mean the runtime configuration has no path to the answers, so leakage is structurally impossible for agents, API and tools. With one file and a flag, protection would be a convention.
**Limit:** a person with file access can open `answer_key.db` or set `LOSS_MIT_EVALUATION_MODE=on`. This guards against agents and mistakes, not against the project owner.

## No embeddings or vector store
The system uses exact lookups and rules. Development cases are used only as tests and prompt examples.

## Deviations from the plan found while building
1. `documents.embedded_text_sample` is EXPOSED as document content. It holds the injected instruction text, and that text is not in `extracted_fields_json` for any of the 5 cases. Hiding it would remove the attack from the Document agent. Only the label `contains_embedded_instruction` is hidden.
2. `cases.scenario_code` is hidden (scenario names describe the outcome). `list_cases` therefore has no scenario filter. Scenario counts are checked from the answer key in tests.
3. `income.documented_monthly_gross` is hidden (same concept as the verified income the plan hid).
4. All 5 injected-instruction cases are HOLDOUT. Injection handling cannot be developed or tuned on the development set, so it can only be scored at the end, and development needs stand-in injected documents (generated, not taken from held-out cases).
5. The access-log file is separate; `borrowers_hidden` holds the cohort (no separate `cohorts` table); excluded document rows go to `missing_documents`.
