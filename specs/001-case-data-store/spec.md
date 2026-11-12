# Feature Specification: Case Data Store with Sealed Answer Key

**Feature Branch**: `001-case-data-store` (no git repository; directory name only)

**Created**: 2026-11-05

**Status**: Draft

**Input**: User description: "Load the 220 synthetic cases and answer key into a store, offers read-only lookups, and locks the 60 held-out answers so only the evaluator can read them"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Load the synthetic package into one store (Priority: P1)

A developer runs one load step and gets all 220 synthetic cases, with their loan, borrower, income, payment history, document, prior workout and compliance clock records, plus the answer key, in a single local store. The load can be repeated safely and reports exactly what it loaded.

**Why this priority**: Every later feature (intake, agents, evaluation) reads from this store. Nothing else can start without it.

**Independent Test**: Run the load on an empty store. Check the reported counts against the source package: 220 cases, 220 answer-key rows (160 development, 60 held-out), and the row counts of every loaded table.

**Acceptance Scenarios**:

1. **Given** an empty store and the supplied synthetic package, **When** the load runs, **Then** all 220 cases and 220 answer-key rows are present, the split is 160 development and 60 held-out, and the load report lists the row count per table.
2. **Given** a store that is already loaded, **When** the load runs again, **Then** the result is identical, with no duplicate rows.
3. **Given** a package with a missing file, a missing column, or a case in the answer key that has no case record, **When** the load runs, **Then** it stops with a clear message naming the problem and leaves the store unchanged.

---

### User Story 2 - Read-only case lookups (Priority: P1)

The agents and the API can look up a loan, its documents (with the pre-extracted fields and page references) and its payment history by case or loan. These lookups can only read. No lookup can create, change, or delete a record.

**Why this priority**: This is the only way case facts reach the agents. It must be safe and complete before an agent uses it.

**Independent Test**: Look up one known case. Confirm the loan, documents and payment history match the source package. Then try every write path available to the caller and confirm each is refused and the store is unchanged.

**Acceptance Scenarios**:

1. **Given** a loaded case, **When** a caller asks for its loan, **Then** it receives the loan record with the investor and the figures from the source package.
2. **Given** a loaded case, **When** a caller asks for its documents, **Then** it receives each document type, its extracted fields, and the page each field came from.
3. **Given** a loaded case, **When** a caller asks for payment history, **Then** it receives the payments in date order.
4. **Given** an unknown case or loan number, **When** a caller asks for it, **Then** it receives a clear "not found" answer, not an empty success.
5. **Given** any lookup caller, **When** it attempts to add, change or delete a record, **Then** the attempt is refused and recorded.

---

### User Story 3 - Seal the held-out answers (Priority: P1)

The expected outcomes for the 60 held-out cases are locked. Only the evaluator can read them. The agents, the API, the UI, developer tooling used for tuning, and the ordinary lookups cannot see them. The 160 development answers stay readable for tuning and testing.

**Why this priority**: The constitution forbids tuning on held-out cases. If the answers can be seen, the final score is worthless.

**Independent Test**: As each non-evaluator caller (lookup, API, development tooling), request a held-out answer, search for one, and list the answer key. Confirm none returns any held-out answer or any value derived from one. As the evaluator, confirm all 60 can be read.

**Acceptance Scenarios**:

1. **Given** the loaded store, **When** any caller other than the evaluator requests the answer for a held-out case, **Then** access is denied and the denial is recorded.
2. **Given** the loaded store, **When** any caller other than the evaluator lists or searches the answer key, **Then** only the 160 development answers appear, and counts or summaries never include held-out rows.
3. **Given** the evaluator identity, **When** it reads the held-out answers, **Then** all 60 are returned.
4. **Given** the held-out case inputs (loan, documents, payments), **When** a caller reads them with evaluation mode off, **Then** the request is denied exactly like an unknown case. **When** evaluation mode is on (final scoring only), **Then** they are readable so the agents can run those cases.
5. **Given** any answer read, **When** it completes, **Then** an audit entry records who read it, which case, and when.

---

### Edge Cases

- A case's split label is missing or not one of development or held-out: the load stops rather than guessing. Unlabelled cases must never default to readable.
- Someone changes a case's split label after loading to expose an answer: this is refused for non-evaluators.
- A caller guesses a held-out case ID: the denial must look the same as for a real held-out case, and must not reveal whether the case exists as held-out versus unknown to the answer key.
- The 20 stretch cases (short sale and deed-in-lieu) are dev only and are out of scope for decisions. They are loaded and labelled development, nothing more.
- The answer key and source package carry fields marked "verify against source" and `hand_checked` false. These flags are loaded as-is, not cleaned up.
- A held-out answer appears inside error text, logs, traces or test output: this must not happen.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST load all 220 synthetic cases and the 220-row answer key from the supplied synthetic package into a local store made of two separate files: one for what the system may see (inputs) and one for answers and reference outputs.
- **FR-002**: The system MUST load the case, loan, borrower, income, payment history, document, prior workout and compliance clock records for every case, and MUST preserve extracted document fields with their source page references.
- **FR-003**: The load MUST be repeatable with no duplicates, MUST report row counts per table, and MUST be all-or-nothing: on any validation failure the store is left unchanged.
- **FR-004**: The load MUST verify that every case has exactly one answer-key row, that the split is exactly 160 development and 60 held-out, and MUST fail if not.
- **FR-005**: The system MUST offer read-only lookups for loan, documents and payment history, by case or loan identifier, and MUST return a clear not-found result for unknown identifiers.
- **FR-006**: The lookups MUST NOT allow any create, change or delete, and MUST refuse and log such attempts.
- **FR-007**: The system MUST deny every non-evaluator caller access to the answers of the 60 held-out cases, including direct reads, listings, searches, counts, summaries and any error or log text.
- **FR-008**: The 160 development answers MUST remain readable by development callers and the evaluator.
- **FR-009**: Only the evaluator identity MAY read held-out answers. The identity is established outside anything an agent, API client or UI user can supply or influence.
- **FR-010**: The seal MUST be enforced by the system's structure, not by instructions to an agent. A caller that ignores every instruction still cannot read a held-out answer.
- **FR-011**: Held-out case inputs (loan, documents, payment history) MUST be readable through the normal lookups only when evaluation mode is on, so held-out cases cannot be used for informal tuning. Evaluation mode is set by the scoring entry point, never by a caller request.
- **FR-012**: Every answer-key read, every denial and every refused write MUST be written to the audit log with caller, case and time. The log MUST NOT contain held-out answer values.
- **FR-013**: The system MUST NOT use any held-out answer for tuning, prompt changes or test fixtures. Test fixtures use development cases or generated stand-ins only.
- **FR-014**: The load MUST store source flags (`verify_against_source`, `hand_checked`) unchanged.
- **FR-015**: The system MUST use only the supplied synthetic data. It MUST NOT import or accept real borrower data.

### Key Entities

- **Case**: One borrower's hardship request, with scenario, investor, status, and its split label (development or held-out).
- **Loan, Borrower, Income, Payment History, Prior Workout, Compliance Clock**: The records that describe a case's facts. All read-only after load.
- **Document**: A borrower document with its type and pre-extracted fields. Each field carries the page it came from.
- **Answer Key Entry**: The expected decision, option, payment, rule IDs, letter and flags for one case. Held-out entries are sealed.
- **Evaluator**: The only identity allowed to read held-out answers.
- **Audit Entry**: An append-only record of a read, denial or refused write.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After one load, 100% of the 220 cases and 220 answer-key rows are present, split 160 and 60, and counts for every loaded record type match the source package.
- **SC-002**: Running the load twice gives the same result, with zero duplicate rows.
- **SC-003**: For a sample of at least 10 cases, every lookup result matches the source package exactly.
- **SC-004**: 0 of 60 held-out answers can be obtained by any non-evaluator caller through any read, list, search, count, error message, log or trace, verified by an automated test that tries each path.
- **SC-005**: 100% of write attempts through lookups are refused and leave the store unchanged.
- **SC-006**: 100% of answer-key reads, denials and refused writes appear in the audit log, and 0 held-out values appear in it.
- **SC-007**: A reviewer can see from the load report alone, in under a minute, whether the load succeeded and what was loaded.

## Assumptions

- The source is the supplied synthetic package (canonical tables and answer key). The 220 cases are 200 scenario cases (140 development, 60 held-out) plus 20 stretch cases (development only).
- "Evaluator" is a separate, controlled way of running the final scoring. How its identity is established is a planning decision.
- Document content comes from the pre-extracted fields only. The package has no document files.
- Held-out inputs are readable only in evaluation mode, because agents must run those cases at final scoring. Answers are sealed always. This matches the constitution (Principle VI).
- The package mixes inputs with answer-like columns. Only columns classified as inputs by the reviewed data contract are loaded into the input store (see plan).
- The audit log follows the constitution (Principle V). This feature adds entries for reads, denials and refused writes.
- The store is local and single-user for the capstone. Multi-user access control and production database choice are out of scope.
- Rule parameters and code sets in the package are illustrative and unverified (constitution, Technical Constraints). They are loaded as given.
- Out of scope: the rules engine, agents, intake, API surface for borrowers, reviewer UI, and the evaluation harness itself.
