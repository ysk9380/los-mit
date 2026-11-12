# Feature Specification: Rules Engine and Terms Calculator

**Feature Branch**: `002-rules-engine-calculator` (no git repository; directory name only)

**Created**: 2026-11-05

**Status**: Draft

**Input**: User description: "Build a deterministic rules engine and terms calculator for loss mitigation. WHY: investor policy and every payment figure must be correct and traceable; the language model must never decide eligibility or do arithmetic. WHAT: investor policy held in versioned rule files (Fannie Mae 2026.01 first, FHA 2025.12 second, Freddie Mac 2026.02 and Reg X present) with effective dates and rule IDs; given a case snapshot, evaluate which workout options are eligible and why, and compute terms (payment, capitalised amount, rate, term, forbearance or trial schedule); every result cites rule ID and rule-set version; adding an investor means adding a rules file only. OUT OF SCOPE: agents, LLM calls, API, UI, disposition options, bankruptcy and foreclosure. SUCCESS: unit tests pass against the development cases' expected decisions and terms (within $1); unknown or missing inputs return an explicit 'cannot decide' result rather than a guess; a rule value change needs no code change."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Evaluate Fannie Mae options for a case (Priority: P1)

A downstream step (an agent, a test, or a reviewer tool) hands the engine one case's facts and gets back, for each workout option the investor offers, whether the borrower is eligible and why, in the investor's own order of preference, plus the recommended option. Every line cites the rule ID and the rule-set version it used. The engine never guesses: if a fact it needs is missing or unknown, it says so.

**Why this priority**: This is the core of the system. Fannie Mae is the largest group of cases (104 of 220) and the first investor named.

**Independent Test**: Run the engine on each core development Fannie Mae case, with the inputs a prior step would supply, and compare the recommended option and decision with the answer key.

**Acceptance Scenarios**:

1. **Given** a Fannie Mae case with a resolved temporary hardship and complete inputs, **When** options are evaluated, **Then** each option is listed as eligible or not eligible with the rule IDs that decided it, and the recommended option equals the answer key.
2. **Given** a case that meets no option's rules, **When** options are evaluated, **Then** the result is a denial recommendation listing every failed rule ID, and it is marked as needing review.
3. **Given** a case where a required fact is missing, **When** options are evaluated, **Then** the result is "cannot decide", naming each missing fact and the rule that needs it. No option is recommended.
4. **Given** the same inputs, **When** the engine runs twice, **Then** the results are identical.

---

### User Story 2 - Compute workout terms (Priority: P1)

For the recommended option, the calculator produces the figures a letter and a reviewer need: new monthly payment, amount added to the balance, interest rate, term, any forborne or deferred amount, and the trial or repayment schedule. Every figure comes from code reading the rule values, never from a language model.

**Why this priority**: Payment figures are checked to the dollar against the answer key and drive the borrower letter.

**Independent Test**: For each core development case with a recommended option, compute terms and compare the post-workout payment with the answer key within $1.

**Acceptance Scenarios**:

1. **Given** a case recommended for a modification, **When** terms are computed, **Then** the new payment, capitalised amount, rate and term are returned, and the payment is within $1 of the answer key.
2. **Given** a case recommended for a repayment plan, deferral or forbearance, **When** terms are computed, **Then** the schedule (instalments and dates) is returned and the payment is within $1.
3. **Given** a result, **When** a reader inspects it, **Then** each figure shows the rule ID, the rule-set version, and the inputs used, so it can be re-computed by hand.
4. **Given** missing or inconsistent inputs for a calculation, **When** terms are requested, **Then** the result is "cannot decide" with the missing items, not an estimate.

---

### User Story 3 - Add FHA by rules file only (Priority: P2)

FHA 2025.12 is added, and its cases (partial claim, FHA modifications) are evaluated and calculated, by adding its rules file and configuration only. No engine or calculator code changes.

**Why this priority**: The brief requires that adding an investor needs no code change. FHA is the proof.

**Independent Test**: Run the same engine on core development FHA cases. Then add a small invented investor file in a test and confirm it is evaluated with no code edit.

**Acceptance Scenarios**:

1. **Given** the FHA rules file, **When** FHA cases are evaluated, **Then** results match the answer key for decision, option and payment (within $1) for the core development FHA cases.
2. **Given** a new investor rules file placed in the rules folder with matching configuration, **When** a case for that investor is evaluated, **Then** results come back with that investor's rule IDs and version, with no change to engine code.
3. **Given** a rules file with an unknown rule type or a missing effective date, **When** it is loaded, **Then** loading fails with a message naming the problem.

---

### User Story 4 - Change a rule value without code (Priority: P2)

A policy owner changes a number in a rules file (for example a payment-reduction target or a maximum term) and the next run uses it. A new rule-set version can be added next to the old one and cases are evaluated under the version in effect on the evaluation date.

**Why this priority**: Investor policy changes often, and traceability requires that old decisions still point to the version they used.

**Independent Test**: Edit one numeric rule value in a copy of a rules file, re-run a case, and confirm the output changes and cites the changed version. No code is touched.

**Acceptance Scenarios**:

1. **Given** a changed rule value, **When** the case is re-run, **Then** the outcome reflects the new value.
2. **Given** two versions of one investor's rules with different effective dates, **When** a case is evaluated, **Then** the version in effect on the evaluation date is used and cited.
3. **Given** an evaluation date before every available version's effective date, **When** a case is evaluated, **Then** the result is "cannot decide" naming the date problem.

---

### User Story 5 - Freddie Mac and Reg X rule sets available (Priority: P3)

The Freddie Mac 2026.02 and Reg X files are loaded, validated and queryable (version, effective date, rule IDs). Freddie Mac option evaluation uses the same engine and is scored when its rules are ready, but is not required for this feature to be accepted.

**Why this priority**: The files are in the package and must not be broken by the loader, but FNMA and FHA come first.

**Independent Test**: Load all four files, list their versions and rule IDs, and confirm each validates.

**Acceptance Scenarios**:

1. **Given** the four rule files, **When** they are loaded, **Then** each reports its investor, version, effective date and rule IDs.
2. **Given** a Reg X rule ID, **When** it is looked up, **Then** its text and version are returned.

---

### Edge Cases

- A fact is present but null, empty, or the wrong type: treated as missing and reported, never defaulted.
- A fact is present and contradicts another (for example stated and verified income far apart): the engine uses only the figure the caller marks as the evaluation figure and does not choose between them.
- Hardship classification is not supplied or is not a recognised value: "cannot decide".
- The investor is unknown, or its rules file is absent: "cannot decide", never a fallback to another investor.
- Borrower is just over or under a limit (a ratio or month count exactly at the threshold): the rule states whether the limit is inclusive, and boundary values are tested on both sides.
- Rounding: money is rounded the way the rule file says and always the same way. A payment differing by one cent from the answer key is within tolerance. A difference over $1 is a failure to investigate, not to loosen.
- A rule value that is marked "verify against source" in the file: still used, and the output states that the value is unverified.
- Disposition options (short sale, deed-in-lieu), bankruptcy and foreclosure situations: not evaluated. The result states these are out of scope and does not return a recommendation for them.
- Several options are eligible: the investor's hierarchy order decides the recommendation, and the others are listed with their eligibility.
- A loan that already received a prior workout: prior workout counts and dates are inputs to the rules, and a limit on repeated workouts can make the borrower ineligible.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Investor policy MUST live only in versioned rule files, each with an investor, a version, an effective date, an optional superseded version, a source note, and rule IDs with descriptions. No policy value may appear in code or prompts.
- **FR-002**: The system MUST load Fannie Mae 2026.01, FHA 2025.12, Freddie Mac 2026.02 and Reg X from the supplied package, and MUST reject any file with a missing effective date, version, rule ID or unknown rule type, naming the problem.
- **FR-003**: Given a case's facts, the system MUST evaluate each option the investor defines and return eligible or not eligible, the rule IDs that passed and failed, and the reason for each failure.
- **FR-004**: The system MUST order eligible options by the investor's hierarchy and recommend the highest one. If none is eligible it MUST return a denial recommendation with all failed rule IDs.
- **FR-005**: Every result MUST cite the rule ID and the rule-set version (investor, version, effective date) for each conclusion and each computed figure.
- **FR-006**: The system MUST compute, for the recommended option, the figures that apply: new payment, amount added to the balance, interest rate, term, forborne or deferred amount, and the trial, repayment or forbearance schedule.
- **FR-007**: All calculations MUST be deterministic code reading rule values. No language model may perform arithmetic or decide eligibility, and the engine MUST NOT call any model.
- **FR-008**: When any needed fact is missing, null, unrecognised or inconsistent, the system MUST return a "cannot decide" result that lists each missing item and the rule that needs it. It MUST NOT guess, default, or return a partial recommendation.
- **FR-009**: The system MUST select the rule-set version in effect on the case's evaluation date, and MUST return "cannot decide" if no version applies.
- **FR-010**: Adding an investor MUST need only a new rules file and configuration. No code change.
- **FR-011**: Changing a rule value in a rules file MUST change results on the next run without any code change.
- **FR-012**: The engine MUST take as input only what a prior step could know: the case facts from the data store, plus the hardship classification, the evaluation income figure and the document findings supplied by earlier steps. It MUST NOT read the answer key.
- **FR-013**: The engine MUST be repeatable: the same inputs and rule files MUST give identical results, including ordering.
- **FR-014**: Rule values flagged as unverified in a file MUST be reported as unverified in any output that uses them.
- **FR-015**: The system MUST NOT evaluate disposition options, bankruptcy or foreclosure situations, and MUST say so explicitly if a case needs them.
- **FR-016**: Every result MUST carry enough detail (inputs used, rule IDs, values, intermediate figures) for a reviewer to recompute the figure by hand.
- **FR-017**: The engine MUST NOT use protected attributes or any field that is a stand-in for one.

### Key Entities

- **Rule Set**: One investor's policy at one version: investor, version, effective date, superseded version, source note, unverified flag, option hierarchy, parameters, and rules.
- **Rule**: One testable policy statement with an ID, the option it applies to, a description, and a guide reference.
- **Parameter**: A named value used by rules and calculations (for example a payment-reduction target or maximum term).
- **Case Facts**: The inputs for one evaluation: loan, borrower and income figures, delinquency, prior workouts, hardship classification, evaluation income, document findings, evaluation date.
- **Option Evaluation**: Option, eligible or not, passed and failed rule IDs, reasons.
- **Recommendation**: The chosen option, a denial, or "cannot decide", with the rule-set version.
- **Terms**: The computed figures and schedule for the recommended option, each with its rule ID and inputs.
- **Cannot-Decide Result**: A list of missing or invalid items and the rules that need them.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every core development Fannie Mae case (S1-S9), the recommended decision and option equal the answer key, and the post-workout payment is within $1. Reported as a count out of the total, with failures listed.
- **SC-002**: The same result for the core development FHA cases, achieved by adding the FHA rules file only.
- **SC-003**: 100% of results cite at least one rule ID and a rule-set version. 100% of computed figures show their rule ID and inputs.
- **SC-004**: For a test set where each needed fact is removed in turn, 100% of runs return "cannot decide" naming the missing fact, and 0% return a recommendation.
- **SC-005**: Changing one numeric rule value in a rules file changes the affected result with 0 lines of code changed.
- **SC-006**: Adding an invented investor file (with configuration only) lets cases for it be evaluated with 0 lines of code changed.
- **SC-007**: Running the same case 100 times gives 100 identical results.
- **SC-008**: Every threshold in every rule is tested on both sides of its boundary.
- **SC-009**: All development scores are reported with real numbers, including failures. The 60 held-out cases are not used.

## Assumptions

- Hardship classification (temporary, permanent, disaster, imminent default) comes from an earlier step. The engine takes it as an input. Tests supply it from the development answer key as a labelled test input, because the data store hides it.
- The evaluation income figure and document findings (complete, missing, stale) also come from earlier steps. Tests use values the answer key implies or the source tables hold. How those earlier steps decide is outside this feature.
- The answer key's "incomplete notice" outcomes are decided by the intake and document steps, not by this engine. For those cases the engine, given incomplete inputs, returns "cannot decide". Tests check that, not an approval.
- Scoring uses the 140 core development cases (S1-S9). The 20 stretch cases (short sale, deed-in-lieu) are out of scope. The held-out 60 are never used here.
- Freddie Mac option evaluation is accepted as stretch for this feature: the file loads and is queryable, and its cases are scored if the rules can be applied without code changes. Reg X is loaded and queryable. Calculating Reg X deadlines belongs to the compliance clock, a separate feature.
- Rule values in the package are illustrative and each file is marked "verify against primary source". They are used as given and reported as unverified until a person confirms them against the investor guides. No value is invented.
- The engine reads a case snapshot from the data store (feature 001), plus the prior-step inputs above. It does not read the answer key or the held-out cases.
- Money uses fixed-precision arithmetic with a documented rounding rule per figure. Tolerance for comparisons is the answer key's tolerance ($1).
- "A new investor needs only a rules file" holds when the investor's policy can be written with the engine's existing condition operators and calculation methods. An investor needing a new calculation procedure needs new code for that procedure.
- SCRA protection and foreclosure status do not change eligibility, because the brief gives no rule for them. They are passed through as flags for the reviewer and the compliance clock. An active bankruptcy returns "cannot decide" (out of scope).
- The engine's functions take the case snapshot plus the prior-step inputs described above, not the snapshot alone.
- Out of scope: agents, language model calls, the API, the UI, letters, the compliance clock, disposition options, bankruptcy and foreclosure.
