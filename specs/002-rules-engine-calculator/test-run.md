# Test run record (spec 002)

Run 2026-11-06 from a clean state: `.venv` and `data/built` deleted, dependencies reinstalled, spec 001 loader run, then `pytest tests -q`.

**Result: 349 passed, 0 failed, 0 skipped** (39 from spec 001, 310 for the rules engine).

## Core development cases against the answer key (no held-out case was read)

| Investor | Cases | Decision | Option | Expected rule IDs cited | Payment within $1 | Other figures | Incomplete-notice cases |
|---|---|---|---|---|---|---|---|
| FNMA | 63 | 63/63 | 63/63 | 63/63 | 47/47 | 116/116 | 8/8 |
| FHA | 49 | 49/49 | 49/49 | 49/49 | 38/38 | 96/96 | 9/9 |
| FHLMC (not tuned) | 28 | 28/28 | 28/28 | 28/28 | 21/21 | 33/33 | 4/4 |

"Payment" is post-workout P&I where the key states it (modifications), otherwise the post-workout payment. "Other figures" are capitalised amount, rate, term, partial claim, deferred balance, principal forbearance and repayment-plan months where the key states them. Reinstatement cases have no payment in the key.

## What these numbers do and do not show
- **They show** the engine plus the enriched rule files reproduce the package's reference logic on 140 development cases.
- **They do not show** correctness against the investor guides. Every rule and parameter is UNVERIFIED.
- **Test inputs taken from the development answer key** (clearly labelled as test inputs, because spec 001 hides them): hardship class and status, evaluation income, imminent-default indicator, document findings, **forbearance months and payment reduction** (not derivable, see gap-register.md). The forbearance payments therefore match by construction once those two inputs are supplied; what the engine checks is the limits and the arithmetic.
- **Parameters and rules added by me, calibrated from development reference outputs (UNVERIFIED):** `net_income_factor` 0.78, reinstatement rule RI-001, disaster rule DIS-003, a 12-month deferral minimum. Details in `docs/decisions-rules.md`.
- **Evaluation date** in tests is each case's own application received date.

## Freddie Mac: honest account
Freddie Mac cases were not used to tune anything. Before I looked at any Freddie Mac case the result was **decisions 28/28 and options 26/28** (the two misses were repayment-plan affordability). While diagnosing that rule I printed two Freddie Mac development cases (LM-2026-00029 and -00033) in a comparison table together with Fannie Mae cases. The 0.78 factor is fully determined by the Fannie Mae cases alone, but the final 28/28 is therefore not an untouched result. The clean generalisation figure is the 26/28 above.

## Failures
None remain on development cases. Failures seen and resolved during the build (each traced to a rule-file or calculator error, none by changing a value to fit):
- repayment plan affordability: the 40% housing ratio from the file misclassified three cases; the key follows a surplus test with a 22% income haircut (now `net_income_factor`).
- FHA partial-claim cap: floating remainder 0.0025 made "cap exhausted" false; fixed with a `round` operator in the derived fact.
- imminent-default indicator: absence now means "not passed" unless the hardship is imminent default.

## Not done (need a person)
- T049 confirm every rule and parameter against the primary guides and set `verification.status`.
- T050 SCRA policy and the Freddie Mac scoring scope.
- The Freddie Mac file has a different effective date (2026-03-01) from the others; nothing in the package states why.

## Definition of Done (constitution)
1. Tests exist and pass: yes (349).
2. Decisions cite rule ID and rule-set version: yes, every outcome and figure carries both and its inputs.
3. Audit log: this feature writes nothing; results carry what spec 003 needs to log (rule_id, version, inputs_used).
4. Principles I to III: the engine only recommends; it calls no model; documents are not read.
