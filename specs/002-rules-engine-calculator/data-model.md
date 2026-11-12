# Data Model: Rules Engine

## Rule file (JSON, schema version 2)

| Field | Type | Rule |
|---|---|---|
| schema_version | int | must be 2 |
| rule_set_id | string | for example `FNMA-LM` |
| investor | string | upper case code; must match the case investor code |
| version | string | required |
| effective_date | ISO date | required |
| supersedes | string or null | optional |
| source_notes | string | provenance |
| verification | object | `status` UNVERIFIED or CONFIRMED, `confirmed_by`, `confirmed_on`, `source_ref` |
| rounding | object | `money` mode and places; `rate` places |
| evaluation_hierarchy | map hardship class to ordered list of options | every option must exist in `options` |
| parameters | map name to number or boolean | referenced by `param` nodes; each used name must exist |
| derived_facts | map name to expression | optional, computed once per case |
| options | map option to {category, in_scope, rules[], calc} | `in_scope` false marks disposition options |
| rules | list of rule | unique `rule_id` |

### Rule
`rule_id` (unique), `option` (an option name or `ALL`), `description`, `guide_ref`, `when` (expression, required for in-scope rules), `needs` (optional list of fact names for clearer missing-fact messages), `verification`.

### Option calc
`method` (one of the six), `params` (names referencing `parameters`), `outputs` (the figures it returns).

## Runtime objects

### PriorStepInputs
hardship_class (TEMPORARY, PERMANENT, DISASTER, IMMINENT_DEFAULT), hardship_status (RESOLVED, ONGOING, IMMINENT), evaluation_income (Decimal), imminent_default_pass (bool), document_findings (complete bool, missing list, stale list, illegible list), evaluation_date.

### CaseFacts
Flat map name to value built from the case snapshot (loan, borrower, application, property, prior workouts, payment history) and PriorStepInputs. Missing values are `MISSING`. No answer-class field is ever read. Fact names are listed in `facts.py` and tested.

### RuleOutcome
rule_id, passed (true, false or undecidable), reason, inputs_used (name to value), rule_set (investor, version, effective_date), unverified.

### OptionEvaluation
option, in_scope, eligible (true, false or undecidable), outcomes[], hierarchy_rank.

### EligibilityResult
status (RECOMMENDED, NO_RETENTION_OPTION, CANNOT_DECIDE), recommended_option, options[], missing[] (fact, rule_id), scope_flags[], requires_review (always true), requires_second_reviewer (true when NO_RETENTION_OPTION), rule_set, unverified.

### Figure
name, value (Decimal), unit, rule_id, method, inputs_used, formula_ref.

### Terms
option, figures[], schedule[] (number, due_date, amount, component), rule_set, unverified, or a CannotDecide with missing[].

## Validation rules
- A rule file with missing effective date, version, rule_id or unknown operator or method is rejected, naming the file and path.
- Two versions of one investor with identical effective dates are rejected.
- Every `param` and `fact` reference must resolve at load time (parameters) or be a known fact name.
- No float literals in `when` or `calc` for money. Numbers are parsed as Decimal.
- `in_scope: false` options are never evaluated and appear as "not evaluated: out of scope".

## State transitions
None. The engine is stateless and pure.
