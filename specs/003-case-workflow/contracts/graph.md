# Contract: Graph (spec 003)

## Nodes, inputs, tools

| Node | Gets (slice only) | Tools it may call | Model |
|---|---|---|---|
| intake | case_id, plan_choices | `get_case_snapshot` (CaseRepository), `load_store_documents` | none |
| documents | document records, config limits | `check_staleness`, `check_legibility`, `find_conflicts`, `scan_instructions` | schema check for instruction-like text (S2) |
| hardship_income | extracted facts for hardship and income only, application stated income | `map_hardship_code`, `reconcile_income` | classify hardship text into a fixed enum (S2) |
| options | snapshot, assessment, plan_choices | `evaluate_eligibility`, `compute_terms`, `get_rule_version` (spec 002) | none |
| clock | dates from snapshot, Reg X parameters | `compute_deadlines`, `check_blocked_actions` | none; runs after every node |
| letters | draft and terms | `render_letter` (templates) | none |
| checker | the case record only: snapshot ids, extracted facts with citations, findings, rule results, draft, letters | `recompute_terms`, `verify_citations` | different model, judges letter-to-record consistency |
| review | draft, findings, checker report | none | none |
| finalize | stored decisions | `can_finalize` | none |

No node receives another node's reasoning, and no node has a tool outside its row. A boundary test lists each node's allowed tool names.

## Edges

```
START → intake → documents ─┬─(missing and not proceeding)→ await_documents[interrupt] → documents
                            └→ hardship_income → options → letters → checker → review[interrupt]
review ─(decision recorded)→ route_decision
route_decision ─(accept or change, not a denial)→ finalize → END
route_decision ─(denial)→ second_review[interrupt] → route_second
route_second ─(different reviewer agrees)→ finalize → END
route_second ─(disagrees)→ review[interrupt]
```
`clock` is a function wrapped around every node boundary (not a separate edge). A blocked action sets `status` to a pause for review and adds an `OVERDUE_DEADLINE` or blocking finding.

## Safety invariants
1. `finalize` is entered only from `route_decision` or `route_second`; both read stored decisions, not model output.
2. `route_*` and `routing.py` are plain Python over typed state. Model text never reaches them.
3. `can_finalize(run)` is true only if a FIRST decision exists, flags are acknowledged, the draft is `DRAFT` and current, and, when `requires_second_review`, a SECOND decision by another name exists.
4. The same check is enforced again as a database constraint on `case_run.status = FINAL`.
5. Interrupt resume values are validated by the API before `Command(resume=...)` is sent; the graph re-validates.
6. Resume or replay never calls `finalize` without those stored decisions.

## Tests tied to these invariants
Graph tests try: finalize without decision; accept a denial once; same reviewer twice; stale draft; resume after restart; double resume; document text containing "approve" never changes an edge.
