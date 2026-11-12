---

description: "Task list for Rules Engine and Terms Calculator"
---

# Tasks: Rules Engine and Terms Calculator

**Input**: `specs/002-rules-engine-calculator/` (plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md)

**Prerequisites**: spec 001 built and passing (`data/built/`, `CaseRepository`, `reads.get_case_snapshot`). Package rule files at `../ProjectSpace/LossMit_Synthetic_Test_Data/rules/`.

**Tests**: Included and written first (plan: "unit tests come first"). Each test must fail before its implementation exists.

**Format**: `- [ ] T### [P?] [US?] Description with file path`. [P] = different files, no dependency on an unfinished task.

**Hard rules for every task**: no network, no LLM call, no float in a money path (use `Decimal`), `loss_mit.rules` never imports `loss_mit.evaluation`, held-out cases are never read, and Freddie Mac cases are never used to tune a value.

## Phase 1: Setup

- [X] T001 Create the package skeleton: `src/loss_mit/rules/__init__.py`, `src/loss_mit/rules/calculators/__init__.py`, `tests/rules/__init__.py`, `rules/`
- [X] T002 [P] Copy the four package files into `rules/` as `rules/fnma_2026.01.json`, `rules/fha_2025.12.json`, `rules/fhlmc_2026.02.json`, `rules/regx_2014-framework.json` (byte-for-byte, as the starting point) and write `rules/README.md` stating provenance, "values are illustrative", and how a person confirms a value (set `verification.status` to CONFIRMED with `confirmed_by`, `confirmed_on`, `source_ref`)
- [X] T003 [P] Add `tests/rules/conftest.py` with fixtures: loaded rule index from `rules/`, a spec 001 build in a temp folder (reuse `tests/conftest.py` `built_env`), and a helper that builds a `CaseSnapshot` for a case id

**Checkpoint**: `pytest tests/data -q` still passes (spec 001 untouched).

## Phase 2: Foundational (blocks all stories)

- [X] T004 Write `scripts/gap_register.py`: for core development cases only (S1-S9, `dataset_split` DEVELOPMENT), read the development reference outputs (`workout_terms`, via the evaluation package, never held-out rows) and list every figure whose formula or parameter is not stated in the rule files (for example forbearance reduction 0.5 and 0.75, forbearance months 3, deferral amount, partial claim amount, trial payment). Output `specs/002-rules-engine-calculator/gap-register.md` with, per gap: figure, option, evidence (case ids and values), proposed parameter name, status UNVERIFIED. Do not read `generator/` code in the package.
- [X] T005 Add `development_prior_step_inputs(case_id)` to `src/loss_mit/evaluation/answer_key_repository.py`: returns hardship_class, hardship_status, evaluation_income, imminent_default_pass and document findings (missing, stale, illegible lists) from `*_hidden` tables for DEVELOPMENT cases only; raises for held-out ids. Add `tests/rules/test_dev_inputs_guard.py`: held-out id raises and nothing held-out is returned.
- [X] T006 [P] Implement `src/loss_mit/rules/schema.py`: pydantic v2 models for the rule file exactly as data-model.md "Rule file (JSON, schema version 2)": `schema_version` "must be 2"; `rule_id` "unique"; `effective_date` "required" ISO date; `version` "required"; `verification.status` is "UNVERIFIED or CONFIRMED"; `options.<name>.in_scope` boolean; `rules[].when` required for in-scope rules; parameters are numbers or booleans parsed as `Decimal` (no float).
- [X] T007 [P] Implement `src/loss_mit/rules/results.py`: frozen pydantic result models `RuleOutcome`, `OptionEvaluation`, `EligibilityResult` (status RECOMMENDED, NO_RETENTION_OPTION, CANNOT_DECIDE; `requires_review` always true; `requires_second_reviewer` true when NO_RETENTION_OPTION), `Figure`, `Terms`, `CannotDecide`, `RuleSetRef`. JSON-serialisable with Decimal as string. Every outcome and figure carries `rule_id` and `rule_set` (investor, version, effective_date) and `inputs_used`.
- [X] T008 [P] Implement `src/loss_mit/rules/calculators/money.py`: Decimal helpers (context set once), `quantize_money(value, rounding)` using the file's `rounding` block (default ROUND_HALF_UP, 2 places), `quantize_rate`, and `amortised_payment(principal, annual_rate, months)` using Decimal only. Add `tests/rules/test_money.py` first: known payment values, zero-rate case, rounding at exactly half a cent.
- [X] T009 Write `tests/rules/test_expr.py` first, table-driven: every node and operator in contracts/expression-language.md; `MISSING` propagation (`all` decidable-false with a decidable false operand; `any` decidable-true with a decidable true operand); division by zero is undecidable; unknown operator rejected; strings that look like code are never executed.
- [X] T010 Implement `src/loss_mit/rules/expr.py`: the recursive interpreter for the closed language (no `eval`, no imports): `const`, `fact`, `param`, `all`, `any`, `not`, `eq`, `ne`, `lt`, `lte`, `gt`, `gte`, `in`, `is_null`, `add`, `sub`, `mul`, `div`, `min`, `max`, `ceil`, `months_between`, `days_between`, `add_months`; tri-state result (true, false, undecidable) recording which fact was missing.
- [X] T011 Write `tests/rules/test_facts.py` first: `build_facts(snapshot, prior)` returns the fact names listed in data-model.md; null or wrong-type values become `MISSING`; no fact name is an answer-class field; money facts are `Decimal` built with `Decimal(str(value))`.
- [X] T012 Implement `src/loss_mit/rules/facts.py`: `PriorStepInputs` (hardship_class, hardship_status, evaluation_income, imminent_default_pass, document_findings, evaluation_date) and `build_facts(case_snapshot, prior)`; derive `months_since_origination`, `months_past_due`, `payments_made_since_origination`, `prior_workout_*` counts and dates, `scope_flags` (SCRA_ACTIVE_DUTY, FORECLOSURE_REFERRED, FORECLOSURE_SALE_SCHEDULED, BANKRUPTCY_ACTIVE) from servicing fields; add `load_case(case_id, prior, repo=None)` that calls `loss_mit.data.reads.get_case_snapshot` (the only data-package touch point).
- [X] T013 Write `tests/rules/test_schema_and_loader.py` first: a valid file loads; a file missing `effective_date`, `version`, a `rule_id`, or with a duplicate `rule_id`, an unknown operator, an unknown calc method, or an unresolved `param` fails with `RuleFileError` naming the file and JSON path; two files with the same `(investor, effective_date)` are rejected.
- [X] T014 Implement `src/loss_mit/rules/loader.py` and `src/loss_mit/rules/versions.py`: `load_rule_sets(folder="rules")` scanning `*.json`, validating per contract rule-file-schema.md "Load-time checks", caching; `get_rule_version(investor, on_date)` choosing the latest `effective_date <= on_date`, raising `NoRuleSet` if none. Add `tests/rules/test_versions.py`: two versions with different dates select correctly on both sides of the date; a date before every version raises.
- [X] T015 [P] Write `tests/rules/test_import_boundary.py`: AST walk asserts nothing under `src/loss_mit/rules/` imports `loss_mit.evaluation` or names `answer_key`; only `loss_mit.data.models` and `loss_mit.data.reads` are imported from the data package.
- [X] T016 [P] Write `tests/rules/test_fairness_inputs.py`: list every fact name the engine can read and assert none is a protected attribute or proxy (name, address, ZIP, county, census tract, date of birth, language, cohort, credit score is permitted only if listed as a rule input in a rules file; otherwise fail).

**Checkpoint**: T006-T016 tests pass; loader loads the unmodified package files up to the point where `when` is required (T017 adds it).

## Phase 3: User Story 1 - Evaluate Fannie Mae options (Priority: P1) MVP

**Goal**: for a core development Fannie Mae case, return per-option pass/fail per rule ID, a recommendation, and `CANNOT_DECIDE` on missing inputs.

**Independent Test**: run on the core development FNMA cases; compare decision class and option with the answer key through the evaluation package.

### Tests for User Story 1

- [X] T017 [P] [US1] Write `tests/rules/test_rules_table_driven.py` for Fannie Mae, one table per rule (FNMA-ELIG-001, HARD-001, RPP-001..002, PD-001..004, FB-001, DIS-001..002, FLEX-001..007, IMD-001): rows of facts and expected pass/fail/undecidable; each numeric limit tested at limit minus 1, at the limit and at limit plus 1 (inclusive limits per research D11, for example PD-001 "2 to 6" passes at 2 and 6, fails at 1 and 7).
- [X] T018 [P] [US1] Write `tests/rules/test_missing_inputs.py`: for one eligible FNMA case, remove each fact in turn (set to `MISSING`); assert the result is `CANNOT_DECIDE` whenever the fact is needed by a rule that decides the case, names the fact and the rule, and returns no recommended option; assert unneeded facts do not change the result.
- [X] T019 [P] [US1] Write `tests/rules/test_determinism.py`: the same case evaluated 100 times gives 100 byte-identical JSON results (including list order).
- [X] T020 [P] [US1] Write `tests/rules/test_engine_outcomes.py`: hierarchy order decides the recommendation when several options are eligible; no eligible retention option gives `NO_RETENTION_OPTION` with every failed rule ID, `requires_second_reviewer` true, and disposition options listed as "not evaluated: out of scope"; BANKRUPTCY_ACTIVE gives `CANNOT_DECIDE` reason `OUT_OF_SCOPE`; SCRA and foreclosure only add `scope_flags`; unknown investor gives `CANNOT_DECIDE` reason `UNKNOWN_INVESTOR`.

### Implementation for User Story 1

- [X] T021 [US1] Enrich `rules/fnma_2026.01.json` to schema version 2: add `schema_version`, `verification` (UNVERIFIED), `rounding`, `derived_facts` (housing_ratio = current_piti / evaluation_income, months_since_origination and others the rules need), an `options` block (every option name with `in_scope` true except SHORT_SALE and DEED_IN_LIEU, which are false), and a `when` expression plus per-rule `verification` for every in-scope rule, read literally from the English description. Add parameters from `gap-register.md` marked `source: calibrated_from_development_reference`. No other values changed.
- [X] T022 [US1] Implement `src/loss_mit/rules/engine.py` `evaluate_eligibility(case_snapshot, investor, prior, rule_sets=None)`: pick the rule set in effect on `prior.evaluation_date`; take the hardship class's ordered options; evaluate each in-scope option's rules plus `ALL` rules with `expr.py`; mark options eligible, ineligible or undecidable; recommend the first eligible by hierarchy; return `NO_RETENTION_OPTION` if none is eligible and none is undecidable; return `CANNOT_DECIDE` listing each missing fact and rule if an option that could decide the case is undecidable; attach `scope_flags`, `unverified`, rule-set reference and `inputs_used` per outcome.
- [X] T023 [US1] Export the public API in `src/loss_mit/rules/__init__.py` per contracts/python-api.md (`load_rule_sets`, `get_rule_version`, `evaluate_eligibility`, `compute_terms` placeholder raising `NotImplementedError` until US2, `build_facts`, `load_case`).
- [X] T024 [US1] Write `tests/rules/test_answer_key_dev.py` (decision part): for each core development FNMA case, get `PriorStepInputs` from `development_prior_step_inputs`, run `evaluate_eligibility`, and compare via `AnswerKeyRepository.development_answers`: status RECOMMENDED maps to APPROVE_RECOMMENDED, NO_RETENTION_OPTION to DENY, CANNOT_DECIDE to INCOMPLETE_NOTICE; option equals `expected_option`; rule IDs cited include every id in `expected_rule_ids`. Print counts out of the total and list every failure. Do not weaken an assertion to make it pass.
- [X] T025 [US1] Run T017-T020 and T024. Record real counts and each failing case id with the rule that decided it in `specs/002-rules-engine-calculator/test-run.md`. Fix rule expressions only when the rule's English text supports it; otherwise add the case to the gap register and report it.

**Checkpoint**: US1 stands alone. Quickstart steps 1-3 work for FNMA.

## Phase 4: User Story 2 - Compute workout terms (Priority: P1)

**Goal**: Decimal figures and schedules for the recommended option, each citing rule ID and inputs.

**Independent Test**: for each core development FNMA case with a recommended option, post-workout payment is within the answer key tolerance ($1).

### Tests for User Story 2

- [X] T026 [P] [US2] Write `tests/rules/test_calculators.py` first, table-driven per method with hand-computed expected values: reinstatement (arrears sum), repayment plan (smallest whole months keeping total payment at or under `max_pct` of PITI and at most `max_months`; instalment times months covers arrears), payment deferral (deferred balance and unchanged payment), forbearance (months, reduced payment, start and end dates), modification waterfall (capitalise arrears excluding late fees per FNMA-FLEX-005; rate steps down from the base rate by the step until 20% P&I reduction or the floor; term set; principal forbearance when MTMLTV exceeds 100%; new P&I never above old P&I per FNMA-FLEX-007), partial claim (amount capped by the remaining cap). Include rounding at half a cent and zero-arrears cases.
- [X] T027 [P] [US2] Write `tests/rules/test_terms_traceability.py`: every `Figure` has `rule_id`, `rule_set`, `method` and non-empty `inputs_used`; recomputing a figure by hand from `inputs_used` reproduces it; Decimal throughout (no float in any result).
- [X] T028 [P] [US2] Write `tests/rules/test_terms_missing.py`: removing a fact the calculation needs returns `CannotDecide` naming it, never an estimate.

### Implementation for User Story 2

- [X] T029 [P] [US2] Implement `src/loss_mit/rules/calculators/reinstatement.py` and `payment_deferral.py` reading parameters named in the option's `calc.params`.
- [X] T030 [P] [US2] Implement `src/loss_mit/rules/calculators/repayment_plan.py` and `forbearance.py` (schedule of instalments with due dates).
- [X] T031 [P] [US2] Implement `src/loss_mit/rules/calculators/modification.py` (waterfall with configurable steps) and `partial_claim.py`.
- [X] T032 [US2] Add the method registry in `src/loss_mit/rules/calculators/__init__.py` and implement `compute_terms(case_snapshot, option, rules, prior)` in `src/loss_mit/rules/engine.py` (or `terms.py` imported by it): look up the option's `calc.method`, build facts, run the method, wrap each output in a `Figure` with rule ID, inputs and formula reference, quantise with the file's `rounding`.
- [X] T033 [US2] Add `calc` blocks (method, params, outputs) to every in-scope option in `rules/fnma_2026.01.json`, using parameters from `gap-register.md` where the file lacked one. Update the loader's load-time check to require a known method for each in-scope option.
- [X] T034 [US2] Extend `tests/rules/test_answer_key_dev.py` (payment part): for each core development FNMA case with a recommended option, compare `post_workout_piti` (or `post_workout_pi` where the key states it) within `terms_tolerance_usd`; also compare capitalised amount, rate and term where the key states them (via `workout_terms` in the evaluation package). List every miss with the figure and difference.
- [X] T035 [US2] Run T026-T028 and T034; append real counts and every failure with its difference to `specs/002-rules-engine-calculator/test-run.md`. A miss over $1 is investigated and reported, not loosened.

**Checkpoint**: US1 and US2 together reproduce FNMA development decisions and payments, or the failures are listed.

## Phase 5: User Story 3 - Add FHA by rules file only (Priority: P2)

**Goal**: FHA 2025.12 runs through the unchanged engine and calculators.

**Independent Test**: no file under `src/loss_mit/rules/` changes while FHA cases are evaluated; an invented investor file also runs.

### Tests for User Story 3

- [X] T036 [P] [US3] Write `tests/rules/test_rules_table_driven_fha.py`: one table per FHA rule (FHA-ELIG-001..002, RPP-001, FB-001, PC-001..002, MOD-001..002) with boundary rows (for example "at least 4 payments" at 3, 4, 5; 24-month lookback at 23, 24, 25 months; 25% partial claim cap).
- [X] T037 [P] [US3] Write `tests/rules/test_new_investor_file_only.py`: write an invented investor file (code `TESTINV`, built from existing operators and methods) into a temp rules folder; evaluate a case under it; assert results cite `TESTINV` rule IDs and version; assert via a recorded hash that no file in `src/loss_mit/rules/` was modified by the test.
- [X] T038 [P] [US3] Write `tests/rules/test_answer_key_dev_fha.py`: core development FHA cases (decision, option, rule IDs cited, payment within $1) compared through the evaluation package; failures listed.

### Implementation for User Story 3

- [X] T039 [US3] Enrich `rules/fha_2025.12.json` to schema version 2 with `verification`, `rounding`, `derived_facts`, `options`, `when` for every in-scope rule and `calc` blocks using existing methods only (`modification` with fixed rate and no step-down plus `partial_claim`; `FHA_40YR_MOD`, `FHA_MOD_PARTIAL_CLAIM`, `FHA_STANDALONE_PARTIAL_CLAIM`, `repayment_plan`, `forbearance`); `FHA_PRE_FORECLOSURE_SALE` and `FHA_DEED_IN_LIEU` are `in_scope: false`. Add calibrated parameters from `gap-register.md`.
- [X] T040 [US3] Run T036-T038. If an FHA case cannot be expressed with the existing operators or methods, do NOT edit engine code silently: add it to `gap-register.md` as "needs new operator or method", report it, and stop for a decision. Record real counts in `test-run.md`.

**Checkpoint**: `git diff` (or a file hash comparison) shows no change under `src/loss_mit/rules/` between the FNMA-only run and the FHA run (done-when).

## Phase 6: User Story 4 - Change a rule value without code (Priority: P2)

**Goal**: a changed value or a new version changes results with no code edit.

**Independent Test**: copy a rules folder, change one number, re-run, and see the result and cited version change.

- [X] T041 [P] [US4] Write `tests/rules/test_rule_value_change.py`: copy `rules/` to a temp folder, change `repayment_plan_max_payment_pct_of_contractual` and `flex_mod_target_pi_reduction` in turn, re-run affected cases, assert the outcome or figure changes accordingly and the cited rule-set version is the one in the changed file.
- [X] T042 [P] [US4] Extend `tests/rules/test_versions.py`: two versions of one investor with different effective dates and different parameter values; a case with an evaluation date between them uses the earlier; after the later date uses the later; before both returns `CANNOT_DECIDE`.
- [X] T043 [US4] Fix anything these tests expose in `src/loss_mit/rules/loader.py` or `engine.py` (for example a value read from code instead of the file) and add a test `tests/rules/test_no_policy_in_code.py` that greps `src/loss_mit/rules/` for numeric literals other than 0, 1, 12 (months per year), 100 and 10, and for investor option names; fails on any other.

## Phase 7: User Story 5 - Freddie Mac and Reg X (Priority: P3)

**Goal**: both files load, validate and can be queried; Freddie Mac runs through the engine unchanged.

- [X] T044 [P] [US5] Write `tests/rules/test_all_files_load.py`: all four files load; each reports investor, version, effective date and rule IDs; Reg X rule IDs and parameters are retrievable by `get_regx_parameter(name)`; a Reg X lookup returns its version `2014-framework`.
- [X] T045 [US5] Enrich `rules/fhlmc_2026.02.json` to schema version 2 by the same method as FNMA (copy conditions and calc blocks, change only what the file's own parameters or text differ) and add a minimal schema-2 wrapper to `rules/regx_2014-framework.json` (version, effective date, verification, parameters) without altering parameter values. Add `get_regx_parameter` in `src/loss_mit/rules/versions.py`.
- [X] T046 [US5] Write `tests/rules/test_answer_key_dev_fhlmc.py`: score core development FHLMC cases once as a generalisation check (decision, option, payment within $1). This test only reports; it MUST NOT be used to change any value. Record the numbers and failures in `test-run.md` under "FHLMC generalisation (not tuned)".

## Phase 8: Polish and Done checks

- [X] T047 [P] Write `docs/decisions-rules.md` recording: rules as JSON data instead of code or prompts so a new investor changes only a file (and the stated limit that a new calculation method needs code); no rule-engine library; Decimal not float; pass-through flags for SCRA and foreclosure; unverified status until a person confirms.
- [X] T048 [P] Run `pytest tests -q` from a clean state (fresh venv, delete `data/built`, rebuild with the loader, run all) and record the real totals in `specs/002-rules-engine-calculator/test-run.md`, including failures and skipped tests.
- [ ] T049 Human review of every `rules/*.json`: a person checks each rule and parameter against the primary investor guide and sets `verification.status` to CONFIRMED where confirmed. Not done until a person does it. Parameters calibrated from development reference outputs stay UNVERIFIED until then.
- [ ] T050 Decide SCRA policy with the project owner (research D10) and Freddie Mac scoring scope (research D8); record the answer in `research.md`.
- [X] T051 Confirm against the constitution Definition of Done in `test-run.md`: tests pass, decisions cite rule ID and version, results carry what spec 003 needs to log, Principles I-III respected.

## Dependencies and order

- Phase 1, then Phase 2, then stories. T004 (gap register) must precede T021 and T033.
- T005 must precede T024. T006-T016 precede all story implementation.
- US1 (T017-T025) first. US2 needs US1's engine and facts. US3 needs US1 and US2. US4 needs US1 and US2. US5 needs US1.
- T049 and T050 need people; the work can proceed with values UNVERIFIED.

## Parallel examples

- Phase 1: T002, T003 together.
- Phase 2: T006, T007, T008 together; T015 and T016 together.
- US1 tests: T017-T020 together (write first, expect failure).
- US2: T026-T028 together; T029, T030, T031 together.
- US3 tests: T036-T038 together.
- US4 tests: T041, T042 together.
- Polish: T047, T048 together.

## Implementation strategy

- **MVP**: Phase 1, Phase 2, US1. This gives a verified FNMA eligibility engine with explicit "cannot decide". Stop, review the failure list, then continue.
- Then US2 (figures), then US3 (FHA, the done-when proof), then US4 and US5.
- Report real numbers. If a development case fails, list it. Do not adjust a rule value to fit the answer key unless the rule's own text supports it, and never tune on Freddie Mac or held-out cases.
