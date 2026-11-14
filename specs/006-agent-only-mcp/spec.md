# Feature Specification: Agent-Only Processing with MCP Tools

**Feature Branch**: `feature/ysk/agent-only` (specs are named by directory: `006-agent-only-mcp`)

**Created**: 2026-11-12

**Status**: Draft

**Input**: User description: "Agent-only case processing with MCP tools. The prototype runs a plain-code standard path first and treats the agent as an optional second opinion with a fallback to that path. Make the agents the only path for the steps that have an agent version (documents, hardship and income, options), have them get case context through MCP tool calls instead of inline Python tools, and stop a case in a visible, re-runnable failed state when an agent cannot finish. Keep the safety gates, the audit log and replay. Keep testing lite."

## Background (what changes and what does not)

Today (spec 005) the document, hardship/income and options steps each run a plain-code **standard path** first. The agent then proposes, and the standard path confirms, adds or discards its claims, and also supplies the whole result when the agent fails. The agents call **inline tools**: Python functions registered in the program.

This feature changes three things:

1. **The agent becomes the only path** for those three steps. The standalone standard path, its authority and its fallback are removed.
2. **Facts reach agents through MCP tool calls** served by a local MCP server. The inline tool registry is replaced.
3. **An agent that cannot finish stops the case** in a visible failed state that a reviewer can re-run. There is no silent result and no hidden fallback.

It does **not** change: the functions that do the real work (date and OCR checks, conflict detection, the instruction-text pattern scan, income reconciliation, the rules engine and calculators), the human decision gates, the audit log, replay, or the rules and calculators themselves. Those functions stay as the implementation behind the tools.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The agents are the only path, and every claim is still tied to a tool result (Priority: P1)

A case runs. The document, hardship/income and options agents each work out their part by calling tools. There is no plain-code pass running beside them and no standard result to fall back on. Each agent's final answer is accepted only if every claim in it is supported by what its own tool calls returned. A claim with no support is rejected and the agent is asked to try again once. If it still cannot give a supported answer, the run fails (Story 2).

**Why this priority**: This is the core of the request. It also holds the constitution's lines that money and eligibility come from deterministic code (II) and that document text is data (III), now that the agent is the only path.

**Independent Test**: Run a clean demo case and a case with a missing document. Confirm the findings, hardship result, income basis and option explanations in the case record each came from an agent run, that no step ran outside an agent, and that every figure and finding matches what a tool returned.

**Acceptance Scenarios**:

1. **Given** a case with one required document missing, **When** the document agent finishes, **Then** the case records that document as missing, the request to the borrower names it, and the finding is traceable to a tool result in the log.
2. **Given** an agent answer that contains a claim no tool result supports (for example a document it never looked up, or a figure no tool returned), **When** the answer is checked, **Then** the claim is rejected, the agent is asked once to correct it, and the rejection is logged.
3. **Given** a case where the agents ran, **When** the reviewer opens the case, **Then** the recommendation, rule IDs, rule-set version and figures are present, and every figure came from the rules engine through a tool, never from the model's own words.
4. **Given** the system is started, **When** it is configured with agents switched off, **Then** it refuses to start or refuses to process cases and says why. Agents-off is not a supported mode.

---

### User Story 2 - When an agent cannot finish, the case stops visibly and can be re-run (Priority: P1)

An agent can fail in four ways: the model is unreachable, its answer is invalid twice, it reaches its step or time limit, or it repeats the same call. In every case the case stops in a visible **agent stopped** state, the reason is recorded, and nothing else about the case is filled in on its behalf. The reviewer sees the state and the reason in the case list and on the case, and can re-run the case with one action.

**Why this priority**: With no standard path, this is the only safe way to handle failure. A silent empty result would let a missing document or a conflict go unflagged.

**Independent Test**: Make the model unreachable and submit a case. Confirm the case stops with the reason shown, has no findings or recommendation from that step, and that after the model is back a re-run completes it.

**Acceptance Scenarios**:

1. **Given** the model is unreachable, **When** a case reaches an agent step, **Then** the case stops in the agent-stopped state with the reason "model unavailable" and no findings, hardship result or recommendation for that step.
2. **Given** an agent reaches its step limit, time limit or repeat limit, **When** the run ends, **Then** the case stops in the agent-stopped state with the matching reason.
3. **Given** a case in the agent-stopped state, **When** the reviewer chooses re-run, **Then** the case starts again from the step that stopped, the earlier failed run stays in the history, and the new run is logged separately.
4. **Given** a case in the agent-stopped state, **When** the borrower views their status, **Then** they see that the case is still being processed and are not shown agent or model details.
5. **Given** a stopped case, **When** the reviewer looks for a decision control, **Then** none is offered until the agent step has completed. A case that stopped cannot be approved, edited, or rejected.

---

### User Story 3 - Agents get their facts through MCP tools, with the same limits as before (Priority: P1)

Every fact an agent uses (the documents on file, their dates and OCR confidence, the required-document list, the hardship and income lines, the eligibility result, computed terms, the rule-set version, and, for the reviewer assistant, the case record) comes from a call to a tool served by an MCP server running on the same machine. Each agent may call only its own listed tools. A call to any other tool is refused and logged. Raw borrower document text is never returned to the document agent or the assistant. Step, time and repeat limits apply. Every call is written to the audit log and a replay rebuilds the case from the log without calling the server or the model.

**Why this priority**: This is the second stated goal, and the existing safety properties (allow-lists, untrusted text, auditability) must survive the move.

**Independent Test**: Run a case and confirm each tool call appears in the audit log with its tool name, inputs and result; ask an agent to use a tool outside its list and confirm a refusal is logged; replay the case with the MCP server stopped and confirm the same result.

**Acceptance Scenarios**:

1. **Given** an agent run, **When** it asks for a fact, **Then** it obtains it through an MCP tool call, and the audit log shows the call, its inputs and its result.
2. **Given** an agent requests a tool not on its list, **When** the call is made, **Then** it is refused, a refusal entry is logged, and the agent can continue.
3. **Given** a document that contains instruction-like text, **When** the document agent runs, **Then** the text itself is not returned by any tool, the document is flagged by the system's pattern scan with its document and page, and the recommendation equals that of the same case without the text.
4. **Given** a completed case, **When** it is replayed with the MCP server not running, **Then** the replay reproduces the draft and final state from the log alone and makes no tool or model call.
5. **Given** an MCP server that is unreachable, **When** an agent step starts, **Then** the case stops in the agent-stopped state with the reason "tools unavailable".
6. **Given** the reviewer assistant, **When** a reviewer asks a question, **Then** it answers only through read-only tools and still cannot approve, deny, change, clear or send anything.

---

### User Story 4 - The human decision gates are unchanged (Priority: P1)

Nothing in this feature gives a model the ability to decide. A reviewer still approves, edits or rejects every case; a denial or rejection still needs a second, different reviewer; letters stay drafts and nothing is sent. No MCP tool can approve, deny, finalize, send or change a decision.

**Why this priority**: Constitution principle I. Removing the standard path must not move any decision authority to a model.

**Independent Test**: List every tool the server exposes and confirm none writes a decision, a review, a letter status or a send. Run a denial and confirm it cannot finish without a second reviewer.

**Acceptance Scenarios**:

1. **Given** the full list of MCP tools, **When** each is inspected, **Then** none can approve, deny, finalize, send or modify a review or letter.
2. **Given** a denial, **When** the first reviewer decides, **Then** the case waits for a different second reviewer before finishing.
3. **Given** a finished case, **When** its log is read, **Then** every approval, edit or rejection is attributed to a named person.

---

### Edge Cases

- The agent gives a valid answer that is wrong in a way no tool result contradicts (for example a plausible but unhelpful explanation). The check only proves support from tool results, not that the prose is good. The reviewer remains the decision maker and the explanation is labelled as the agent's.
- The model succeeds on the second try after a rejected answer. Both attempts are logged.
- A re-run produces different findings from the failed run. Both runs stay in the history; only the latest completed run drives the draft.
- A case with no required documents missing and no conflicts. The agent must say so, and a "nothing found" answer is supported only if the relevant tools were called and returned nothing.
- Two cases run at the same time while the model is slow. Each fails or completes on its own limits.
- A case already finished under the old behaviour (before this change). Its stored result and log remain readable and replayable.
- The advisory letter checker model is unavailable. This does not stop the case: its result is advisory, and the case shows the check as skipped, as it does today.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: For the documents, hardship/income and options steps, the system MUST obtain the result only from the step's agent. The standalone plain-code standard path, its authoritative role, and its fallback MUST be removed.
- **FR-002**: The system MUST accept an agent's answer only if every claim in it is supported by a result the agent's own tool calls returned, and MUST reject an unsupported claim, ask the agent once to correct it, and log the rejection.
- **FR-003**: When an agent cannot finish (model unavailable, two invalid answers, step limit, time limit, repeat limit, or tools unavailable), the system MUST stop the case in a visible agent-stopped state with the reason recorded, and MUST NOT fill in findings, a hardship result, an income basis, explanations or a recommendation for that step.
- **FR-004**: A reviewer MUST be able to re-run a stopped case with one action. The earlier failed run MUST remain in the history, and the new run MUST be logged separately.
- **FR-005**: A case in the agent-stopped state MUST NOT offer approve, edit or reject, and MUST show in the case list and case view that it is stopped and why.
- **FR-006**: The borrower's view of a stopped case MUST say the case is still being processed and MUST NOT show agent, model or tool details.
- **FR-007**: The system MUST NOT support an agents-off mode. If agents cannot be used at start-up, it MUST say so clearly instead of processing cases without them.
- **FR-008**: Agents MUST obtain every fact they use through tool calls to an MCP server. The existing inline tool registry MUST be removed, and no agent MUST have access to data except through an MCP tool.
- **FR-009**: The MCP server MUST run locally on the same machine as the API and MUST be configured by the environment file, not by code.
- **FR-010**: Each agent MUST have a configured allow-list of tools. A call to a tool outside the list MUST be refused and logged, and MUST NOT stop the run.
- **FR-011**: Raw borrower document text MUST NOT be returned to the document agent or to the reviewer assistant by any tool. Instruction-like text MUST be flagged with its document and page by the system's pattern scan.
- **FR-012**: The system MUST keep step limits, time limits and repeat detection for every agent run, with the limits held in configuration.
- **FR-013**: Every MCP tool call MUST be written to the audit log with its tool name, inputs, result, case, run and step, and a case MUST be replayable from its log alone with no call to the MCP server or the model.
- **FR-014**: All date, OCR, conflict, pattern-scan, income, eligibility and calculation work MUST remain deterministic code behind the tools. A model MUST NOT do arithmetic or decide eligibility, and every decision MUST still cite its rule ID and rule-set version.
- **FR-015**: The reviewer assistant MUST use only read-only tools served by the MCP server and MUST remain unable to approve, deny, change, clear or send anything. Requests to do so MUST still receive a fixed refusal.
- **FR-016**: No MCP tool MAY approve, deny, finalize, send, or change a review, decision or letter status. Denials MUST still require a second, different reviewer, and letters MUST remain drafts.
- **FR-017**: The reviewer's activity view MUST show each agent's steps with the tool called, its inputs and result, and for a stopped case the stop reason. It MUST no longer show "standard checks supplied the result" or "found by checks".
- **FR-018**: The advisory letter checker MUST remain a single model call that is advisory only. Its deterministic checks (recompute of outcome and terms, citation check, letter figures) are not a standard path for an agent step and MUST remain.
- **FR-019**: Cases and logs created before this change MUST remain readable and replayable.
- **FR-020**: The tests that covered only the removed standard path MUST be deleted. A small set of focused checks MUST remain or be added for: no tool can approve or send, untrusted text never reaches an agent, a denial needs a second reviewer, the audit hash chain, the agent-stopped state and re-run, and the MCP tool boundary (allow-list refusal, tools unavailable). Results MUST be reported only if actually run.

### Key Entities

- **Agent run**: one attempt by an agent at its step of a case. Has the agent, the model, the outcome (completed or the reason it stopped), the steps taken, and the claims accepted or rejected. A case can have several, including failed ones.
- **Agent-stopped state**: a case status meaning an agent could not finish. Carries the agent, the reason, and the time. Leaves no partial results from that step.
- **Tool call**: one request from an agent to the MCP server. Has the tool, inputs, result or refusal, and its place in the run. Always logged.
- **Tool allow-list**: the set of tools each agent may call, held in configuration.
- **Claim**: a statement in an agent's final answer that can be checked against a tool result (a missing document, a stale document, a conflict, a hardship class, an income basis, an option and its rules).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a run of the demo cases, 100% of findings, hardship results, income bases and option explanations stored in the case record trace to an agent run and to at least one logged tool result. None come from a separate plain-code pass.
- **SC-002**: With the model unreachable, 100% of submitted cases stop in the agent-stopped state with a reason shown, and none reach the review step with an empty or invented result.
- **SC-003**: A reviewer can re-run a stopped case in one action, and the case reaches review once the model is available.
- **SC-004**: A tool call outside an agent's allow-list is refused and logged in 100% of attempts, and no tool the server exposes can approve, deny, finalize, send or change a review or letter.
- **SC-005**: For each of the synthetic injection sentences used in demos, the document is flagged with its document and page, the recommendation and figures equal those of the same case without the sentence, and no raw document text is returned by any tool.
- **SC-006**: A completed case replays from its log with the same draft and final state, with the MCP server and the model both unavailable.
- **SC-007**: The API starts from one command and reads all model and server settings from the environment file.
- **SC-008**: The final report states how many checks were actually run and their results, and states plainly anything not run.

## Assumptions

- The MCP server runs as a local process on the same machine as the API. Remote servers are out of scope.
- The reviewer assistant uses the same MCP server, restricted to read-only tools.
- The advisory letter checker stays a single model call and is not part of the agent-only change.
- "The agent's answer is checked against what its own tool results returned" is kept. This is what keeps constitution principles II and III intact once the standard path is gone. A claim with no support is rejected.
- Agent quality is not measured against a plain-code baseline in this feature, because the baseline is removed. Earlier measurements (spec 005) used a 4-case smoke run and are not evidence of a rate. A larger agent-only measurement is out of scope here; if wanted it is a separate piece of work.
- Models remain local (Ollama) and are named in configuration. The default agent model is qwen2.5:7b. A 7B model failed to complete in some earlier runs, so the stopped state may be seen often until limits or model choice are tuned.
- A re-run restarts the stopped step only; earlier steps' results are kept.
- Testing is kept light: a small number of focused checks (FR-020), no large rewrite of the existing suite.

## Constitution check (amendments needed)

The constitution (v1.1.0) principles I to VI are kept as written. Principle VII needs a wording change, and a version bump with a short written reason, which this spec calls out explicitly:

- **VII, second bullet** says "Use deterministic code where code is enough. Add an agent or an LLM call only where judgement is needed." This feature makes the agent the only path for three steps whose plain-code version already works. **Proposed amendment**: "Use deterministic code for facts, calculations and checks, exposed to agents as tools. Agents do the judgement and sequencing; they never replace the deterministic code behind the tools." Reason: the owner chose an agent-only design, with the deterministic functions retained as tools.
- **VII, third bullet** ("Don't add libraries, services, or abstractions that no requirement needs"). An MCP server is a new local service. It is justified here by an explicit owner requirement, and should be recorded as such in the plan.
- **Technical Constraints** should add that tools are served over MCP by a local server configured from the environment file.
- **II and III** are met by FR-002, FR-011 and FR-014, not by a change of wording.
- **Definition of Done, item 3** (writes to the audit log) is met by FR-013.

The amendment is a decision for the owner; the plan should not proceed until it is made or the spec is changed.

## Out of Scope

- Real file upload, OCR or PDF extraction.
- Real authentication.
- Sending letters.
- New agents or new tools beyond replacing the existing ones with MCP equivalents.
- Changing the rules bundles, calculators or thresholds.
- Remote or shared MCP servers, and MCP servers from other vendors.
- A new measured evaluation of agent quality (see Assumptions).
