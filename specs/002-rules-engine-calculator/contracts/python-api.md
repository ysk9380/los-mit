# Contract: public API (`loss_mit.rules`)

Plain functions. Spec 003 calls them. Spec 014 may wrap them as tools unchanged. No function reads the answer key, the network, or a model.

| Function | Returns |
|---|---|
| `load_rule_sets(folder="rules") -> RuleSetIndex` | validated and cached index. Raises `RuleFileError` naming file and path. |
| `get_rule_version(investor, on_date) -> RuleSetRef` | investor, version, effective_date, verification status. Raises `NoRuleSet` if none in effect. |
| `evaluate_eligibility(case_snapshot, investor, prior, rule_sets=None) -> EligibilityResult` | per-option pass/fail per rule ID, recommendation, flags |
| `compute_terms(case_snapshot, option, rules, prior) -> Terms` | Decimal figures, schedule, each with rule_id and inputs |
| `build_facts(case_snapshot, prior) -> CaseFacts` | exposed for tests and for spec 003 logging |

## Behaviour
- `investor` must match a loaded file; else `CANNOT_DECIDE` (reason UNKNOWN_INVESTOR), never a fallback.
- Version used is the one in effect on `prior.evaluation_date`.
- Same inputs and files give an identical result, including list order.
- `case_snapshot` is a spec 001 `CaseSnapshot`. A helper `load_case(case_id, prior)` calls `get_case_snapshot` and is the only place the data package is touched.
- Results are frozen pydantic models, JSON serialisable (Decimal as string), so they can be logged and cited.
