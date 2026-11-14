# Contract: MCP tools (spec 006)

One local MCP server, `python -m loss_mit.mcp_server`, streamable HTTP at `LOSS_MIT_MCP_URL` (default `http://127.0.0.1:8765/mcp`), loopback only. It opens the stores read-only. **No tool writes anything and none can approve, deny, finalize, send, or change a review, decision or letter** (FR-016); a test lists the tools and fails if any name or description suggests otherwise.

## Binding
Every tool takes two bound parameters, `case_id` and `run_no`, supplied by the client, not the model. The model-facing schema omits them. Unknown or held-out cases return the same `not_found` error as the API.

## Result shape (decided during implementation)
Every tool returns a JSON **object**. A list result is returned as `{"items": [...]}` (the SDK would otherwise split a list into several content blocks and drop an empty one). Keys that start with an underscore (`_evidence`, `_full`) are **for the system only**: the client keeps them in the evidence ledger and the audit log and removes them before a result is shown to a model (`registry.model_view`). They hold the quoted text of instruction-like fragments, the conflicting values, and the full rules-engine output. This replaces the separate system-only `get_flag_evidence` tool in the first draft of this contract: the same guarantee (a model never sees raw document text) is enforced in one place and covered by one test.

## Errors
A tool returns `{"error": "<short reason>"}` for bad arguments or missing data (the agent can continue). Transport failure raises `ToolsUnavailable` in the client and stops the agent run with `TOOLS_UNAVAILABLE`.

## Tools and allow-lists (`config/agents.yaml`)

### Document agent (`required_tools`: the five checks)
| Tool | Args | Returns | Notes |
|---|---|---|---|
| `required_documents` | none | list of document types | from `config/required_documents.yaml` and the case |
| `list_documents` | none | `[{document_type, received_date, document_date, ocr_confidence}]` | no text |
| `check_completeness` | none | `{required, present, missing}` | |
| `check_staleness` | none | `[{document_type, age_days, page_citation}]` | limit from `config/workflow.yaml` |
| `check_legibility` | none | `[{document_type, ocr_confidence, page_citation, reason}]` | |
| `find_conflicts` | none | `[{fact, documents, pages}]` | values withheld from the model view; kept in the log |
| `scan_instructions` | none | `[{document_type, page, text_withheld: true}]` | quoted text is withheld from the model; the node fetches evidence for the reviewer separately (see below) |

### Hardship/income agent (`required_tools`: `map_hardship_code`, `reconcile_income`)
| Tool | Args | Returns |
|---|---|---|
| `get_application_facts` | none | coded application facts |
| `map_hardship_code` | none | `{hardship_class, hardship_status, basis, support}` (class may be null) |
| `read_hardship_letter` | none | `{untrusted: true, quoted_text, instruction_like}` |
| `list_income_lines` | none | stated lines and source documents |
| `reconcile_income` | none | `{evaluation_income, income_basis, discrepancy, unresolved, lines}` |

### Options agent (`required_tools`: `evaluate_eligibility`, `compute_terms` for the recommended option)
| Tool | Args | Returns |
|---|---|---|
| `evaluate_eligibility` | none | `{status, recommended_option, cannot_decide_reason, options: [{option, outcome, rules}], rule_set}`; the full engine result in `_full` |
| `compute_terms` | `option` | `{option, status, missing, figures: [{name, value}]}`; full figures (rule ids, inputs used, formula refs) in `_full` |
| `get_rule_version` | none | investor and rule-set version |
(`get_eligibility_result` is removed: nothing is precomputed any more.)

### Reviewer assistant (read-only record tools)
`get_case_summary`, `get_term(name)`, `get_rule_result(option)`, `get_document_fact(document_type)`, `list_findings`, `get_deadlines`, `get_review_history`. Same names and returns as spec 005; they read the stored record through the shared record builder.

### Evidence for the reviewer
The quoted text of instruction-like fragments and the conflicting values travel in `_evidence` on `scan_instructions` and `find_conflicts`. The documents node reads them from the ledger to write the reviewer's findings. A model sees only `{document_type, page, text_withheld: true}` and `{fact, documents}`.

## Client behaviour (`McpToolClient`)
- `specs(allowed)` lists tools, keeps only the allow-listed, strips `case_id` and `run_no` from the schemas.
- `call(name, args)` rejects a name not in the allow-list (logged as `REFUSAL`, same as today), adds the bound parameters, and returns the result JSON.
- Every call goes through the audit wrapper (`call_audited`), so it is logged and can be replayed from the log.
- Connect timeout and call timeout from `LOSS_MIT_MCP_TIMEOUT_S`.
