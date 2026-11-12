# Research: Rules Engine and Terms Calculator

No NEEDS CLARIFICATION remain. Items marked **Confirm** go to task 1 or to a person.

## Findings from the package (read before planning)

- **F1. The supplied rule files are descriptive.** Each rule has `rule_id`, `option`, an English `description` and `guide_ref`. Conditions are not machine readable. Parameters are numbers. So the engine needs conditions added as data (D1).
- **F2. Figures need parameters the files do not hold.** From development reference outputs (workout_terms, dev rows only) the answer key uses figures the files never state: forbearance payment reduction (0.5 for temporary, 0.75 for disaster), forbearance months (3), repayment-plan month choice, the deferral and partial-claim amount formulas, trial payment equals the new PITI. Each must be added to the file as an explicit parameter marked `source: calibrated_from_development_reference` and `UNVERIFIED`, or confirmed from the guides. Task 1 produces a gap register.
- **F3. Representative figures were checked for derivability by hand:** repayment plan months are the smallest whole number where the instalment keeps the total payment at or under 150% of PITI (case LM-2026-00002: 7 months, 1.462 of contractual). Flex mod rate steps down from 6.5% in 0.125% steps (LM-2026-00074: 3.375%, 25 steps). These follow the rule text.
- **F4. Hardship and income labels are hidden by spec 001.** The engine takes them as `PriorStepInputs`.
- **F5. Dispositions sit inside the hierarchy.** SHORT_SALE and DEED_IN_LIEU (and FHA equivalents) are listed after retention options. They are out of scope, so the engine returns `NO_RETENTION_OPTION` (maps to DENY) with a `disposition_referral` note and lists the disposition options as "not evaluated".
- **F6. SCRA is flagged on 10 core development cases, 6 of them expected APPROVE.** So SCRA must not make the engine refuse to decide. It is passed through as a flag.
- **F7. Foreclosure referred or sale scheduled on 27 core development cases, most expected APPROVE.** Eligibility ignores foreclosure (out of scope). The status is passed through as a flag for the compliance clock.
- **F8. Splits.** Core development: FNMA 72 and FHA 52 and FHLMC 36 counts include the 20 stretch cases, so core counts are fewer. Held-out holds FNMA 32, FHA 18, FHLMC 10. Freddie Mac appears in both sets. Exact core counts come from the tests.
- **F9. Passing the answer key proves consistency with the package's illustrative logic, not correctness against investor guides.** All values stay UNVERIFIED until a person confirms them.

## Decisions

### D1 - Rules as JSON data with a closed expression language
- **Decision**: each rule has `when` (an expression tree). Operators: `all`, `any`, `not`, `eq`, `ne`, `lt`, `lte`, `gt`, `gte`, `in`, `is_null`, `fact`, `param`, `const`, and arithmetic `add`, `sub`, `mul`, `div`, `min`, `max`, `ceil`, plus date helpers `months_between`, `days_between`, `add_months`. Evaluated by a small interpreter over `Decimal`, `date` and `bool`. No `eval`.
- **Rationale**: investor policy must be data (Principle II) and a new investor must be a file. The decision to record: rules as JSON data instead of code or prompts, so a new investor changes only a file.
- **Alternatives**: Python lambdas (policy in code); GoRules or another rule library (new dependency, Principle VII); YAML (no benefit over JSON, and the package files are JSON); prompts (forbidden).

### D2 - Calculation methods are code, selected and parameterised by the file
- **Decision**: six methods: `reinstatement`, `repayment_plan`, `payment_deferral`, `forbearance`, `modification` (waterfall with optional rate step-down, principal forbearance and partial claim), `partial_claim`. Each option in a rules file names a method and its parameters.
- **Honest limit**: "adding an investor needs only a file" holds when the investor uses these operators and methods. An investor that needs a new calculation procedure needs a new method in code. FHA's three modification options are expressed as `modification` plus `partial_claim` configuration, which is the proof (done-when).
- **Alternatives**: put loops in the DSL (unsafe and hard to test); one method per investor (breaks the goal).

### D3 - Decimal, never float
- **Decision**: inputs arrive as floats from spec 001 read models. They are converted with `Decimal(str(value))`, which is exact for CSV decimal strings. All arithmetic is `Decimal` with a context set once. Money rounds `ROUND_HALF_UP` to cents, rates to the precision the file states. Rounding mode and precision are declared in the rule file's `rounding` block.
- **Alternatives**: floats (cent drift); fractions (slow, harder to read).

### D4 - Missing-fact tracking, never defaults
- **Decision**: `CaseFacts` returns a sentinel `MISSING` for any null, absent or wrong-type fact. The evaluator records each `MISSING` it touches against the rule that needed it. Any rule that needs a missing fact makes that option `UNDECIDABLE`. If the options needed to decide the case are undecidable, the case result is `CANNOT_DECIDE` listing each missing fact and rule. No partial recommendation.
- **Rationale**: spec FR-008.

### D5 - Prior-step inputs as a typed object
- **Decision**: `PriorStepInputs(hardship_class, hardship_status, evaluation_income, imminent_default, document_findings, evaluation_date)`. `evaluate_eligibility(snapshot, investor, prior)` and `compute_terms(snapshot, option, rules, prior)`. The requested two-argument signature cannot carry these facts.
- **Test supply**: `AnswerKeyRepository.development_prior_step_inputs(case_id)` (evaluation package, development cases only) returns the hidden labels. Tests mark these as test inputs.

### D6 - Version selection by evaluation date
- **Decision**: rule sets are indexed by `(investor, version, effective_date)`. The one in effect on the evaluation date is used: latest `effective_date <= evaluation_date`. If none, `CANNOT_DECIDE`. `get_rule_version(investor, on_date)` returns it.
- **Note**: the supplied FHA file is dated 2025-10-01, FNMA 2026-01-01, FHLMC unknown. Evaluation dates in the package are around 2026-10-15, so all are in effect.

### D7 - Confirmation status in the file
- **Decision**: each file has `verification: {status: UNVERIFIED|CONFIRMED, confirmed_by, confirmed_on, source_ref}` and each rule has the same block. Outputs carry `unverified: true` if any rule or parameter used is not CONFIRMED. A person sets CONFIRMED after checking the guide. Parameters added from calibration carry `source: calibrated_from_development_reference`.

### D8 - Freddie Mac and held-out scope
- **Decision**: Freddie Mac rules mirror Fannie Mae in structure, so FHLMC runs through the engine unchanged. FHLMC development cases are scored once as a generalisation check and **never used to tune** (their failures are reported, not fixed by adjusting values). Held-out cases are never read. FHA remains the planned second investor and the done-when proof.
- **Confirm**: that scoring FHLMC development cases once is acceptable (the brief names FHA second).

### D9 - Scoring set
- **Decision**: core development cases S1-S9 (140). Stretch S10-S11 excluded. INCOMPLETE_NOTICE cases (S4, 21 core) test only that the engine returns `CANNOT_DECIDE` when document findings show missing items, because the notice is produced by the document step.
- **Comparison**: decision class (RECOMMEND maps to APPROVE_RECOMMENDED, NO_RETENTION_OPTION maps to DENY, CANNOT_DECIDE maps to INCOMPLETE_NOTICE), option, and post-workout payment within the answer key's tolerance ($1).

### D10 - SCRA and foreclosure as pass-through flags
- **Decision**: `scope_flags` on the result: `SCRA_ACTIVE_DUTY`, `FORECLOSURE_REFERRED`, `FORECLOSURE_SALE_SCHEDULED`, `BANKRUPTCY_ACTIVE`, `DISPOSITION_REFERRAL`. They do not change eligibility, because the brief gives no rule. They tell the reviewer and the compliance clock. `BANKRUPTCY_ACTIVE` is the one exception: the engine returns `CANNOT_DECIDE` with reason `OUT_OF_SCOPE` (spec FR-015).
- **Risk**: SCRA has statutory protections the brief does not cover. A person should decide whether SCRA should block or alter any option.

### D11 - Boundaries stated in the file
- **Decision**: each comparison in a rule uses an explicit operator (`lte` or `lt`), and the boundary tests exercise both sides. Rule descriptions such as "2 to 6 months" and "<= 12" are read literally (inclusive).

### D12 - Import boundary
- **Decision**: `loss_mit.rules` imports only from `loss_mit.data.models` (types) and `loss_mit.data.reads` (loader helper), never `loss_mit.evaluation`. A test walks the AST.

## Open items
1. Gap register of parameters absent from the supplied files (task 1).
2. Person to confirm values against primary guides and flip status.
3. SCRA policy.
4. Freddie Mac development scoring scope (D8).
