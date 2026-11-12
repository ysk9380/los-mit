# Decisions: rules engine and calculator (spec 002)

## Rules as JSON data instead of code or prompts
A new investor changes only a file. Conditions use a closed expression language evaluated without `eval`. Policy numbers live in `parameters`; a test fails if a policy number or an investor or option name appears in engine, interpreter or calculator code.
**Stated limit:** a new investor needs only a file when it can be written with the existing operators and the six calculation methods. An investor that needs a new calculation procedure needs new code for that procedure. Proven here: FHA, an invented `TESTINV`, and Freddie Mac ran through the unchanged engine.
**Open item:** the vocabulary that classifies prior workouts (which workout types count as flex modifications or trials) is in `src/loss_mit/rules/facts.py`. It is data vocabulary from the package, not a policy value, but a second investor with different workout names would need an edit there. Moving it into the rule file is a reasonable follow-up.

## No rule-engine library
The expression language is about 150 lines and keeps the dependency list unchanged (Principle VII).

## Decimal, never float
Rule numbers load as `Decimal`. Inputs are converted with `Decimal(str(value))`. Money rounds half up to cents. A test checks no float appears in a fact or a result.

## Missing input is a result, not a guess
Any null, absent or wrong-type fact is `MISSING`. A rule that needs one is undecidable. If an undecidable option ranks above the best eligible one, the case is `CANNOT_DECIDE` and each missing fact is named with its rule.

## Pass-through flags
SCRA and foreclosure status do not change eligibility (the brief gives no rule; six of ten SCRA development cases are approvals). Active bankruptcy returns `CANNOT_DECIDE` (out of scope). **SCRA has statutory protections the brief does not cover. A person must decide whether it should block or change any option.**

## Values added to the rule files (all UNVERIFIED)
- `net_income_factor` 0.78 (FNMA, FHLMC): surplus = 0.78 x income - living expenses - other debts - PITI. Calibrated from development reference outputs. It decides repayment-plan length and eligibility.
- Rules added where the supplied file has none: `*-RI-001` (reinstatement: liquid assets cover the reinstatement amount) and `*-DIS-003` (disaster hardship ongoing).
- `payment_deferral_min_months_since_origination` 12 (the rule text states 12; the file had no parameter).
- FHA `FB-001` also covers disaster hardship (the key cites it for FHA disaster forbearance).

## Servicer plan choices are inputs, not computed
Forbearance months (3 or 6) and payment reduction (50%, 75%, 100%) vary by case with no relation to any input or rule value. They are passed in as `PlanChoices`, checked against the file's maximums, and absent means `CANNOT_DECIDE`. Post-modification escrow likewise cannot be derived; the engine holds escrow flat unless supplied, and modifications are compared on P&I.

## What a passing answer-key comparison means
The package's answer key comes from the package's own illustrative logic. Matching it shows the engine and the rule files reproduce that logic, not that the values are right against the investor guides. Confirmation by a person against the primary guides is still open.
