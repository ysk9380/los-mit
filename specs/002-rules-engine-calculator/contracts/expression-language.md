# Contract: expression language

Every node is a JSON object. Evaluation is a recursive interpreter. No `eval`, no imports, no attribute access.

| Node | Meaning |
|---|---|
| `{"const": 12}` | literal. Numbers are Decimal, strings, booleans. |
| `{"fact": "days_past_due"}` | case fact. `MISSING` makes the rule undecidable. |
| `{"param": "repayment_plan_max_months"}` | rule-set parameter. |
| `{"op": "all"/"any", "args": [...]}` | boolean and / or |
| `{"op": "is_null", "args": [x]}` | true for a null value or a missing fact |
| `{"op": "not", "args": [x]}` | negation |
| `{"op": "eq"/"ne"/"lt"/"lte"/"gt"/"gte", "args": [a, b]}` | comparison. Inclusive limits use `lte` or `gte`. |
| `{"op": "in", "args": [a, {"const": [...]}]}` | membership |
| `{"op": "add"/"sub"/"mul"/"div"/"min"/"max", "args": [...]}` | Decimal arithmetic. Division by zero makes the rule undecidable. |
| `{"op": "ceil", "args": [x]}` | round up to a whole number |
| `{"op": "round", "args": [x, places]}` | round half up to `places` decimal places (added during build, needed for the partial-claim cap) |
| `{"op": "months_between"/"days_between", "args": [d1, d2]}` | whole months or days |
| `{"op": "add_months", "args": [date, n]}` | date plus months |

## Missing-fact rule
If any operand needed to decide a node is `MISSING`, the node is `UNDECIDABLE` and the result lists the fact name and rule ID. `any` is decidable only if a decidable true operand exists. `all` is decidable-false if a decidable false operand exists.

## Not allowed
Loops, user functions, string formatting, I/O, randomness, current time. The evaluation date is a fact.

## Calculation outputs as facts
A rule attached to an option may read `calc.<figure>` (for example `calc.plan_months`, `calc.pi_not_increased`). The engine runs the option's calculation method first and supplies its outputs under that prefix. If the calculation lacks inputs, the rule is undecidable and the missing inputs are named.
