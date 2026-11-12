# Implementation Plan: Rules Engine and Terms Calculator

**Branch**: `002-rules-engine-calculator` (no git repo; directory name only) | **Date**: 2026-11-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-rules-engine-calculator/spec.md`

## Summary

A pure-Python, no-network, no-LLM package `loss_mit.rules` that (1) loads and validates versioned rule files in `rules/`, (2) evaluates every option an investor defines and recommends one, and (3) computes terms with `Decimal`. The supplied rule files only hold English rule descriptions and parameters, so they cannot drive an engine by themselves. The plan therefore **enriches them into machine-readable rule files**: each rule gets a `when` condition in a small closed expression language, each option gets a `calc` block naming one of a fixed set of calculation methods, and each file/rule gets a confirmation status. A new investor then needs only a new file, as long as it uses the existing operators and methods (see research D2 for the honest limit).

Input reaches the engine only through spec 001's `CaseRepository` (snapshot), plus a small `PriorStepInputs` object (hardship class, evaluation income, imminent-default indicator, document findings, evaluation date) that earlier steps will supply.

## Technical Context

**Language/Version**: Python 3.14 (3.11 minimum), same environment as spec 001

**Primary Dependencies**: pydantic v2 (rule-file schema and result objects), standard library `decimal`, `datetime`. No new third-party packages.

**Storage**: JSON rule files in `rules/`. No database access in the engine itself.

**Testing**: pytest. Table-driven rule tests and boundary tests first. Answer-key comparison through the evaluation package only.

**Target Platform**: local developer machine

**Project Type**: single library, called as plain functions by spec 003 (graph) and later wrapped as tools

**Performance Goals**: one case evaluated and priced in under 50 ms; rule files loaded once and cached.

**Constraints**: no network, no LLM, no floats in money paths, deterministic ordering, never imports `AnswerKeyRepository`. `loss_mit.rules` must not import `loss_mit.evaluation`.

**Scale/Scope**: 4 rule files (about 80 rules in total), about 14 in-scope options, 140 core development cases scored (see research D9), 6 calculation methods.

## Constitution Check

*GATE: passes before Phase 0 and again after Phase 1.*

| Principle | Result | How |
|---|---|---|
| I. Agent recommends, human decides | Pass | Engine returns recommendations, `NO_RETENTION_OPTION` and `CANNOT_DECIDE`. Never an approval or final denial. Denials carry `requires_second_reviewer` for spec 003. |
| II. Rules are data, code does the math | Pass, with stated limit | Policy values and conditions live in JSON. Arithmetic is Decimal code. A new calculation method kind needs code (D2). |
| III. Documents are data | Pass | Engine takes document findings as typed input. It never reads document text. |
| IV. Synthetic data, fair treatment | Pass | Engine reads no protected attribute. A test lists every fact the engine can read and checks none is protected or a proxy. |
| V. Auditable | Pass | Every result carries rule_id, rule-set version, and inputs used, so spec 003 can log and cite them. |
| VI. Test against the answer key | Pass | Unit tests first. Comparison via evaluation package, development cases only. Held-out never touched. Real numbers reported, including failures. |
| VII. Keep it simple | Pass with note | A small expression language is more than hard-coded Python, but hard-coding is exactly what the constitution forbids. No rule-engine library is added. No `eval`. |
| Tech constraints | Pass | Python and pytest. Rule values stay marked unverified until a person confirms them. |

**Post-design re-check**: Pass. No new dependency.

**Spec amendments (applied)**: `spec.md` Assumptions now state (a) the expression and method limit for "new investor means a file only", (b) SCRA and foreclosure flags are passed through, not decided, (c) the function signature carries prior-step inputs.

## Project Structure

### Documentation (this feature)

```text
specs/002-rules-engine-calculator/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── python-api.md
│   ├── rule-file-schema.md
│   └── expression-language.md
└── tasks.md             # /speckit-tasks, not created here
```

### Source Code (repository root)

```text
rules/
├── fnma_2026.01.json         # enriched copy of the package file
├── fha_2025.12.json
├── fhlmc_2026.02.json
├── regx_2014-framework.json
└── README.md                 # provenance and confirmation instructions

src/loss_mit/rules/
├── __init__.py               # public API
├── schema.py                 # pydantic models for rule files
├── loader.py                 # scan, validate, cache, version selection
├── expr.py                   # safe expression evaluator (no eval)
├── facts.py                  # CaseFacts from CaseSnapshot + PriorStepInputs; missing-fact tracking
├── results.py                # result objects (RuleOutcome, OptionEvaluation, EligibilityResult, Terms, Figure)
├── engine.py                 # evaluate_eligibility
├── versions.py               # get_rule_version
└── calculators/
    ├── __init__.py           # method registry
    ├── money.py              # Decimal helpers, rounding, amortisation
    ├── reinstatement.py
    ├── repayment_plan.py
    ├── payment_deferral.py
    ├── forbearance.py
    ├── modification.py       # waterfall: capitalise, rate, term, principal forbearance, partial claim
    └── partial_claim.py

src/loss_mit/evaluation/
└── answer_key_repository.py  # + development_prior_step_inputs(case_id), development only

tests/rules/
├── test_schema_and_loader.py
├── test_expr.py
├── test_rules_table_driven.py      # one table per rule, both sides of each boundary
├── test_calculators.py
├── test_missing_inputs.py          # remove each fact in turn
├── test_versions.py
├── test_new_investor_file_only.py  # invented investor, no code change
├── test_rule_value_change.py
├── test_determinism.py
├── test_import_boundary.py
├── test_fairness_inputs.py
└── test_answer_key_dev.py          # decision, option, payment within $1, via evaluation package
```

**Structure Decision**: single project, three layers: schema and loader, engine (conditions), calculators (money). Calculators are separate from the engine so figures can be unit tested without eligibility.

## Complexity Tracking

| Choice | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Expression language in JSON | Supplied rule files hold English only. A "new investor is a file" needs conditions as data | Python functions per rule: policy would live in code (violates Principle II) |
| Six calculation methods selected by name | Waterfalls and schedules are procedures, not formulas | Pure formula data: cannot express capitalise-then-step-rate-down loops safely |
| Separate confirmation status per file and rule | Principle and brief require values be confirmed against primary guides | A single note field: cannot tell which rules a person has confirmed |
