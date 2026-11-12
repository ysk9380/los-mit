# Feature Specification: Borrower Portal and Reviewer Workbench

**Feature Branch**: `004-borrower-reviewer-ui` (no git repository; directory name only)

**Created**: 2026-11-07

**Status**: Draft (both clarification questions answered 2026-11-07)

**Input**: User description: "Build a web interface with two areas: a borrower portal and a reviewer workbench. WHY: the demo must show a real person submitting a case and a real reviewer deciding it; the human-in-the-loop principle has to be visible. WHAT: borrower intake page with a hardship request form (loan number, hardship reason and start date, stated income and expenses, intent to keep the home), an upload control for each required document type, and a submit button; after submitting, the borrower sees case status, any request for missing items, and can upload more documents to the same case. Reviewer area with a case list; case detail showing recommendation, rule IDs, document pages, checker flag, injection flag and draft letters; approve, edit or reject; a second-reviewer step for denials. No real login (synthetic data only; production would need borrower authentication). OUT OF SCOPE: real authentication, sending letters, evaluation screens. SUCCESS: a borrower can submit a clean case and a case with a missing document and see the right status; a reviewer can approve, edit and reject; a denial cannot be completed without a second reviewer; the UI never talks to the graph or database directly."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A borrower submits a clean case and sees where it stands (Priority: P1)

A borrower opens the portal and fills in a hardship request: loan number, hardship reason, when the hardship started, stated monthly income and expenses, and whether they intend to keep the home. The page shows an upload control for each document type the case needs. The borrower attaches the documents and submits. The portal then shows a case reference and a plain-language status ("Received", "Under review", "Decision made"). The borrower never sees rule IDs, internal flags or the system's recommendation.

**Why this priority**: It is the first half of the demo and the front door of the whole product. Without it there is no case for a reviewer to decide.

**Independent Test**: Submit one clean case through the portal alone. Confirm a case reference appears, the status reads "Under review" once the documents are complete, and no internal information is shown.

**Acceptance Scenarios**:

1. **Given** a borrower on the intake page, **When** they complete every required field and attach every required document and submit, **Then** they see a case reference and the status "Under review".
2. **Given** the intake form, **When** a required field is empty or invalid (a negative income, a start date in the future, an unrecognised loan number), **Then** submission is refused and the page says which field to fix, without losing what was entered.
3. **Given** a submitted case, **When** the borrower returns with the case reference and loan number, **Then** the page shows the current status and nothing that only a reviewer should see.
4. **Given** a loan number that the system cannot show (unknown, or a case kept back for final scoring), **When** the borrower submits, **Then** the page shows the same "we could not find that loan" message in both situations.

---

### User Story 2 - A borrower with a missing document is asked for it and can add it (Priority: P1)

A borrower submits without one of the required documents. The portal shows the status "We need more from you" and lists each missing, out-of-date or unreadable item in plain words. The borrower uploads the missing item to the same case. The status moves on to "Under review" and the request disappears.

**Why this priority**: It is the second case the demo must show, and it proves a case can pause and resume.

**Independent Test**: Submit a case with one required document left out, confirm the status and the request, upload the item, confirm the status changes and the request is gone.

**Acceptance Scenarios**:

1. **Given** a case submitted without a required document, **When** the borrower views it, **Then** the status is "We need more from you" and the missing document is named.
2. **Given** a case that needs a replacement for a stale or unreadable document, **When** the borrower views it, **Then** the request says the document must be replaced and why in plain words.
3. **Given** a case awaiting documents, **When** the borrower uploads the missing item to the same case, **Then** the request for that item disappears and, when nothing else is needed, the status becomes "Under review".
4. **Given** a case with several items outstanding, **When** the borrower uploads one, **Then** only that item's request disappears.
5. **Given** a case that already has a decision, **When** the borrower tries to upload, **Then** the page says the case is closed to changes.

---

### User Story 3 - A reviewer opens a case and sees what the system recommends and why (Priority: P1)

A reviewer opens the workbench and sees a list of cases with their status, led by those that wait on a person. They open one and see, on one screen: the recommended option or "cannot decide" or "no option"; the figures with the rule ID and rule-set version behind each; the document pages each fact came from; the independent checker's verdict; any flag for instruction-like text in a document; the compliance deadlines; and the draft letters, each clearly marked as a draft.

**Why this priority**: This is the second half of the demo and where the human-in-the-loop principle has to be visible. A reviewer who cannot see why cannot decide responsibly.

**Independent Test**: Open one awaiting-review case and confirm every item above is on screen, with flags shown ahead of the recommendation.

**Acceptance Scenarios**:

1. **Given** cases in several states, **When** the reviewer opens the workbench, **Then** the list shows each case's reference, status and outcome, with cases awaiting a person first.
2. **Given** an awaiting-review case, **When** the reviewer opens it, **Then** the recommendation, every figure with its rule ID and rule-set version, and each citation with document and page are visible.
3. **Given** a case where a document contained instruction-like text, **When** the reviewer opens it, **Then** the flag shows the document, the page and the quoted text, appears before the recommendation, and is labelled as data that was ignored.
4. **Given** a case where the checker disputes the draft, **When** the reviewer opens it, **Then** the dispute and the figure it names appear beside the recommendation.
5. **Given** any draft letter, **When** it is shown, **Then** it is labelled "DRAFT, not sent" and there is no control that sends it.
6. **Given** figures marked unverified, **When** they are shown, **Then** the screen says the rule values are illustrative and not yet confirmed.

---

### User Story 4 - A reviewer approves, edits or rejects, under their own name (Priority: P1)

The reviewer types their name, reads the case, and chooses approve (accept the recommendation), edit (choose a different option the rules engine found eligible, with a reason) or reject (decline the request, with a reason). They must acknowledge every open flag before the choice is accepted. The screen then shows who decided, when, and why.

**Why this priority**: Principle I of the constitution: the system recommends, a human decides. The demo must show that moment.

**Independent Test**: On three separate cases, approve one, edit one and reject one. Confirm each outcome and the recorded name and reason. Try each with the name blank and confirm it is refused.

**Acceptance Scenarios**:

1. **Given** an awaiting-review case, **When** a named reviewer approves with a reason, **Then** the case shows the final outcome with the reviewer's name, time and reason.
2. **Given** an awaiting-review case, **When** the reviewer chooses edit, **Then** only options the rules engine found eligible can be chosen, a reason is required, and the final outcome shows the changed option.
3. **Given** any case, **When** the reviewer submits with no name, a blank name or a system name, **Then** the screen refuses and says a named person is required.
4. **Given** open flags (instruction-like text, income discrepancy, overdue deadline, checker dispute), **When** the reviewer tries to decide without acknowledging each, **Then** the screen refuses and lists the flags still open.
5. **Given** a draft that has gone out of date (a document was added after it was built), **When** the reviewer tries to decide, **Then** the screen says the draft is out of date and offers to re-run the case.
6. **Given** a case with a final outcome, **When** it is opened again, **Then** no decision controls are offered.

---

### User Story 5 - A denial cannot be completed without a second reviewer (Priority: P1)

When the outcome would deny the borrower (the system found no retention option and the reviewer accepts that, or a reviewer rejects a recommended approval), the case does not become final. It moves to a second-review step that only a different named reviewer can complete. The second reviewer sees the first reviewer's name, decision and reason, and either agrees (the case becomes final) or disagrees (the case goes back for a new first review, with both opinions kept).

**Why this priority**: Principle I again: every denial must be reviewed by a second reviewer. It is one of the stated success criteria.

**Independent Test**: Take one denial case through first review, try to complete it as the same person (refused), then as a different person (final). Repeat with a disagreement.

**Acceptance Scenarios**:

1. **Given** a denial recommendation, **When** the first reviewer accepts it, **Then** the case shows "Awaiting second review" and is not final.
2. **Given** a case awaiting second review, **When** the same person (in any capitalisation or spacing) tries to complete it, **Then** the screen refuses and says a different person is required.
3. **Given** a case awaiting second review, **When** a different named reviewer agrees, **Then** the case becomes final as a denial, showing both reviewers' names and reasons.
4. **Given** a case awaiting second review, **When** the second reviewer disagrees, **Then** the case returns to first review and both opinions remain visible.
5. **Given** any denial, **When** a reviewer looks for a way to finish it with one person, **Then** none is offered.

---

### User Story 6 - The interface is a client of the system, never a back door (Priority: P2)

Everything a person does in the portal or the workbench goes through the system's published interface. Neither area reads or writes the case store, the workflow state or the audit log directly, and neither can reach a held-out case or the answer key.

**Why this priority**: A stated success criterion and a constitutional boundary, but it is a property of how the other stories are built rather than something a user does.

**Independent Test**: Run both areas against a stand-in for the system's interface and confirm every screen works; run them with direct access to the stores withheld and confirm nothing breaks.

**Acceptance Scenarios**:

1. **Given** the two areas, **When** their requests are inspected, **Then** every one goes to the system's published interface and none to a database or the workflow engine.
2. **Given** a held-out case reference, **When** typed into either area, **Then** it behaves exactly as an unknown reference.
3. **Given** the interface is unavailable, **When** a person uses either area, **Then** a clear message says so and nothing they entered is silently lost.

---

### Edge Cases

- The borrower submits twice for the same loan: the second submission is refused with a pointer to the existing case, not a second case.
- The borrower closes the page before the documents are attached: the case, if created, shows "We need more from you" with every document listed, and the borrower can continue from the case reference.
- A borrower uploads a file of the wrong type or an empty file: it is refused with a message and the case is unchanged.
- A document contains instruction-like text: the borrower sees nothing unusual; the reviewer sees the flag.
- Two reviewers open the same case: whoever decides first wins; the other is told the case has changed and sees the new state.
- A reviewer's session is left open while a borrower adds a document: the reviewer's next decision is refused as out of date, with the reason shown.
- A case for which the system cannot decide (missing input, out of scope, disposition requested): the workbench shows "cannot decide" with the reason and offers no approve-as-recommended option; the reviewer's choices are limited to a recorded referral or a rejection.
- The borrower says they want to sell rather than keep the home: the portal accepts the request; the workbench shows it as out of scope with a flag to acknowledge.
- An error from the system: the screen shows its plain message and never an internal trace.
- Narrow screens and keyboard-only use: every action is reachable and labelled.

## Requirements *(mandatory)*

### Functional Requirements

**Borrower portal**
- **FR-001**: The portal MUST offer a hardship request form with: loan number, hardship reason, hardship start date, stated monthly income, stated monthly expenses, and whether the borrower intends to keep the home.
- **FR-002**: The form MUST validate each field before submission (required, a date not in the future, non-negative amounts, a choice for intent) and say which field to fix, keeping what the borrower entered.
- **FR-003**: The portal MUST show an upload control for each document type the case needs and say which are required. An upload attaches a prepared synthetic document, with its pre-extracted fields, to the case; the system reads those fields and never the file contents.
- **FR-004**: Submitting MUST open the case through the system's interface, by looking up the synthetic case that matches the loan number, and show a case reference and a plain-language status. The values the borrower typed are kept with the case as the borrower's statement and are shown to the reviewer as such; they do not change the system's recommendation, which comes from the stored case record.
- **FR-005**: The borrower MUST be able to return with the case reference and loan number and see the current status.
- **FR-006**: The borrower's status view MUST show only: the status, any request for missing, out-of-date or unreadable items in plain words, and what happens next. It MUST NOT show rule IDs, figures, recommendations, flags, checker output, other findings or letters.
- **FR-007**: The portal MUST let the borrower upload further documents to the same case while it is awaiting documents, and MUST show the request for an item disappear when it is supplied.
- **FR-008**: A loan number the system cannot show (unknown or held back) MUST produce the same message in both situations.
- **FR-009**: A second submission for a loan that already has a case MUST be refused with a pointer to the existing case.

**Reviewer workbench**
- **FR-010**: The workbench MUST list cases with reference, status, outcome and age, ordering cases that wait on a person first.
- **FR-011**: The case detail MUST show the recommendation, every figure with its rule ID and rule-set version and its unverified marker, every citation with document and page, the checker verdict and checks, every flag, the compliance deadlines with their source rule and status, and the draft letters.
- **FR-012**: Flags MUST appear before the recommendation, and an instruction-like-text flag MUST show the document, page and quoted text and say the text was treated as data.
- **FR-013**: Every letter MUST be labelled as a draft and the interface MUST contain no control that sends one.
- **FR-014**: A reviewer MUST identify themselves by typing a name; the name MUST be shown on every decision. The interface MUST state that names are not authenticated.
- **FR-015**: The reviewer MUST be able to approve, edit (choose another option the rules engine found eligible) or reject, each with a reason; a name, a reason and acknowledgement of every open flag MUST be required.
- **FR-016**: A denial outcome (the reviewer accepts a no-option draft, or rejects a recommended approval) MUST move the case to a second-review step and MUST NOT be completable by the same person or by one person alone.
- **FR-017**: The second reviewer MUST see the first reviewer's name, decision and reason and be able to agree or disagree with a reason; disagreement MUST return the case to first review with both opinions kept.
- **FR-018**: When the system refuses an action (blank name, same person, open flags, out-of-date draft, wrong state), the screen MUST show the system's plain reason and leave the case as it was.
- **FR-019**: For a case the system cannot decide or considers out of scope, the screen MUST show the reason and MUST NOT offer approval of a recommendation that does not exist.

**Boundary and quality**
- **FR-020**: Both areas MUST reach the system only through its published interface. Neither MUST read or write the case store, workflow state or audit log, or reach a held-out case or the answer key.
- **FR-021**: Both areas MUST show a clear message when the interface is unavailable and MUST NOT lose what a person has entered.
- **FR-022**: Both areas MUST be usable by keyboard, with labelled controls and readable contrast, and MUST work on a narrow screen.
- **FR-023**: Neither area MUST use real borrower data or offer real sign-in; both MUST state that the demo uses synthetic data.

### Key Entities

- **Borrower Submission**: What the borrower entered: loan number, hardship reason and start date, stated income and expenses, intent to keep the home, and the documents attached. Becomes a case.
- **Case Reference**: The short identifier the borrower keeps to come back.
- **Borrower Status**: The plain-language state of a case ("Received", "We need more from you", "Under review", "Decision made") plus any requests for items.
- **Document Request**: One missing, out-of-date or unreadable item named in plain words.
- **Case List Entry**: A row in the workbench: reference, status, outcome, age, whether it waits on a person.
- **Case Detail**: Everything a reviewer needs for one case: recommendation, figures with rule IDs, citations, flags, checker report, deadlines, draft letters, review history.
- **Reviewer Decision**: Approve, edit or reject, with name, time, reason and the flags acknowledged. A denial carries two.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A borrower can submit a clean case, from opening the page to seeing a case reference and the status "Under review", in under 5 minutes, with no help.
- **SC-002**: A borrower who submits with one document missing sees the status "We need more from you" and that document named; after uploading it the status changes and the request disappears, in 100% of tested runs.
- **SC-003**: Across every screen the borrower can reach, 0 show a rule ID, figure, recommendation, flag, checker result or letter.
- **SC-004**: A reviewer can open an awaiting-review case and find the recommendation, the rule ID behind a figure, the document page behind a fact, the checker verdict, any instruction flag and the draft letters without leaving the case screen.
- **SC-005**: A reviewer can approve, edit and reject on three separate cases, and each result shows the reviewer's name, time and reason.
- **SC-006**: Across every attempted way to complete a denial (one reviewer once, one reviewer twice, the same name with different capitalisation or spacing, second review skipped), 0 succeed; a different second reviewer completes it.
- **SC-007**: Every refusal by the system (blank name, same person, open flags, out-of-date draft) is shown to the person with its reason in 100% of tested cases, and the case is unchanged.
- **SC-008**: Inspection of all requests made by both areas during the full demo shows 0 that go anywhere except the system's published interface.
- **SC-009**: Typing a held-out case reference into either area gives a response indistinguishable from an unknown reference.
- **SC-010**: Every action in both areas can be done by keyboard alone, and no screen needs horizontal scrolling at phone width.

## Assumptions

- **Dependence on spec 003**: The interface is a client of the case workflow's published interface (spec 003). Where that interface lacks something this feature needs (a list of cases, a borrower-safe status view, looking a case up by loan number, keeping the borrower's statement with the case), the planning step defines the additions to the interface; the interface remains the only route.
- **Identity**: No real login. A borrower returns with the case reference and the loan number; a reviewer types a name. Both are unauthenticated and the screens say so. Production would need real borrower and reviewer authentication, which is out of scope.
- **Borrower-visible wording**: The borrower sees only plain-language status and requests. The final decision is shown as "Decision made" with no detail, because letters are not sent in this feature; telling the borrower the outcome is left to the (out-of-scope) letter step.
- **Thin borrower side, by decision**: The borrower area is kept deliberately simple (an intake form, an upload control, a status page). Most of the effort goes to the reviewer workbench, where the recommendation, its evidence and the safety gate are shown. The form's typed income and expenses are a statement for the reviewer; they are not an input to the rules (the system's inputs come from the stored synthetic case).
- **Upload meaning, by decision**: An upload attaches a document to the case and the existing document step reads its pre-extracted fields. No text recognition is built. Real PDF upload with extraction for two or three demo cases is a stretch goal for later, only if time remains, and is not part of this feature's success criteria.
- **Required documents**: The set of required document types comes from the system, per case, not from the screen. The portal shows what the system says is needed.
- **Edit meaning**: "Edit" is choosing a different option from those the rules engine found eligible, with a reason. Rewording a draft letter is not part of this feature.
- **Held-out cases**: They cannot be reached, as in every earlier feature. The demo uses development cases only.
- **Evaluation**: Scoring against the answer key, the five real embedded-instruction cases and cohort parity checks have no screens here (out of scope).
- **Rule values**: They remain illustrative and unverified; the workbench says so wherever figures appear.
- **Languages and devices**: English only; current desktop and mobile browsers.
- **Out of scope**: real authentication, sending letters, evaluation screens, real PDF upload and extraction (stretch only), voice or phone channels, real borrower data, rewording letters, and any change to the rules or the workflow's decisions.
