# Quickstart: validate spec 002

## Prerequisites
- Spec 001 built (`data/built/` exists) and its tests pass.
- `.venv` active, `pip install -r requirements.txt -e .` done.

## 1. Load the rule files
```bash
python -c "from loss_mit.rules import load_rule_sets, get_rule_version; i=load_rule_sets(); print(get_rule_version('FNMA','2026-10-15'))"
```
Expect FNMA 2026.01, verification UNVERIFIED. Repeat for FHA, FHLMC. A broken file (remove an effective date) must fail naming the file.

## 2. One clean case
Evaluate a development Fannie Mae case with `PriorStepInputs` taken from the development helper. Expect a recommended option, rule IDs per option, rule-set version, and `unverified: true`.

## 3. Missing input
Remove `evaluation_income`. Expect `CANNOT_DECIDE` naming the fact and the rule.

## 4. Rule value change
Copy a rules file to a temp folder, change `repayment_plan_max_months`, re-run. Expect a different schedule and no code change.

## 5. FHA by file only
Run the same engine on a development FHA case. Expect FHA rule IDs and version.

## 6. Tests
```bash
pytest tests/rules -q
```
Expect all pass. The answer-key comparison prints counts for decision, option and payment (within $1) with failures listed.

## 7. Human review
A person checks values against the primary guides, then sets `verification.status` to CONFIRMED per rule. Until then outputs say `unverified`.

Links: [data-model.md](data-model.md), [contracts/](contracts/).
