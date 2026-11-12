# Contract: rule file (schema version 2)

```json
{
  "schema_version": 2,
  "rule_set_id": "FNMA-LM",
  "investor": "FNMA",
  "version": "2026.01",
  "effective_date": "2026-01-01",
  "supersedes": "2025.03",
  "source_notes": "...",
  "verification": {"status": "UNVERIFIED", "confirmed_by": null, "confirmed_on": null, "source_ref": "Servicing Guide D2-3.2"},
  "rounding": {"money": "ROUND_HALF_UP", "places": 2, "rate_places": 6},
  "evaluation_hierarchy": {"TEMPORARY_RESOLVED": ["REINSTATEMENT", "REPAYMENT_PLAN", "PAYMENT_DEFERRAL", "FLEX_MOD"]},
  "parameters": {"repayment_plan_max_months": 12},
  "derived_facts": {"housing_ratio": {"op": "div", "args": [{"fact": "current_piti"}, {"fact": "evaluation_income"}]}},
  "options": {
    "REPAYMENT_PLAN": {"in_scope": true, "rules": ["FNMA-RPP-001", "FNMA-RPP-002"],
                       "calc": {"method": "repayment_plan", "params": {"max_months": "repayment_plan_max_months", "max_pct": "repayment_plan_max_payment_pct_of_contractual"}}},
    "SHORT_SALE": {"in_scope": false, "rules": ["FNMA-SS-001"]}
  },
  "rules": [
    {"rule_id": "FNMA-RPP-001", "option": "REPAYMENT_PLAN", "description": "...", "guide_ref": "D2-3.2-03",
     "when": {"op": "all", "args": [{"op": "eq", "args": [{"fact": "hardship_status"}, {"const": "RESOLVED"}]}]},
     "verification": {"status": "UNVERIFIED"}}
  ]
}
```

## Load-time checks
Required keys, unique rule IDs, every option listed in the hierarchy exists, every rule in an option exists, every `param` resolves, every operator and method is known, effective date parses, no duplicate `(investor, effective_date)`. Failure message names the file and JSON path.

## Adding an investor
Drop a new file in `rules/` using only known operators and methods. No code or config edit. Verified by `tests/rules/test_new_investor_file_only.py`.
