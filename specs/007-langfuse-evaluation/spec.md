# Feature Specification: Agent Evaluation with Self-Hosted Langfuse

**Feature Branch**: `007-langfuse-evaluation` (spec directory; the git branch is the owner's choice)

**Created**: 2026-12-12

**Status**: Draft

**Input**: User description: "Agent evaluation with self-hosted Langfuse. There is no repeatable, comparable way to measure the agents: the current report gives totals for one run but no per-case comparison between runs, so a prompt or model change cannot be judged case by case. The owner chose a self-hosted Langfuse so that nothing leaves the machine. Tracing off by default; a Langfuse outage never affects a case; the audit log stays the record of truth; development cases only in Langfuse, held-out cases never; deterministic scorers against the answer key; run-to-run comparison; held-out evaluation stays local. Testing lite."

## Context

Since spec 006 the agents are the only path for the document, hardship/income and options steps. Whether they do that work well is not measured in a way that can be repeated and compared. A developer who changes a prompt, a model or a limit cannot tell which cases got better and which got worse. This feature adds a local evaluation workbench so that each change can be judged case by case against the answer key, without any case data or result leaving the machine.

Langfuse is a viewing and evaluation aid. It decides nothing, changes nothing in a case and is not the audit record.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Score a run of the development cases (Priority: P1)

A developer starts an evaluation run under a label that names what is being tried (for example the model and prompt version). The run uses a small, fixed evaluation sample of development cases chosen to cover approval, denial and an incomplete package, so it finishes in minutes rather than hours. Each case runs through the real workflow. When the run ends, each case has scores that say whether the outcome, the recommended option, the findings and the figures matched the answer key, whether each agent completed or why it stopped, and how many steps and how much time each agent took. The developer sees the per-case scores and the run totals in the local evaluation workbench.

**Why this priority**: This is the measurement the project lacks. Without it no prompt or model change can be judged, and Principle VI asks that results are tested against the answer key.

**Independent Test**: Run the evaluation on a small set of development cases with a scripted (non-model) agent whose answers are known, and confirm that each case's scores equal the expected comparison with the answer key.

**Acceptance Scenarios**:

1. **Given** the workbench is running and the evaluation sample is loaded as a dataset, **When** the developer starts a run with a label, **Then** every case in the sample gets one set of scores tied to that label, and the run shows totals per score.
2. **Given** a case whose outcome matches the answer key but whose figures do not, **When** it is scored, **Then** the outcome score is a match and the figures score is a mismatch, and the mismatched figures are named.
3. **Given** an agent stops on a case (for example with a step limit), **When** the case is scored, **Then** the stop reason is recorded as that case's agent result, and the outcome scores show the case did not reach a result; the run continues with the next case.
4. **Given** the developer starts a run without a label, **When** the run is requested, **Then** it is refused with a message asking for a label.

---

### User Story 2 - Compare two runs case by case (Priority: P2)

After two runs with different labels, the developer opens a comparison and sees, for each development case, the scores of both runs side by side, so cases that improved, regressed or stayed the same are visible.

**Why this priority**: Comparison is what turns a measurement into a decision about a change. It depends on Story 1.

**Independent Test**: Make two runs that differ on known cases (scripted agents that answer differently on chosen cases) and confirm the comparison shows exactly those cases as changed.

**Acceptance Scenarios**:

1. **Given** two completed runs over the same dataset, **When** the developer compares them, **Then** each case appears once with both runs' scores.
2. **Given** a case that matched in the first run and not in the second, **When** the runs are compared, **Then** that case is visible as a regression.

---

### User Story 3 - See what happened inside one case (Priority: P3)

With tracing switched on, a developer opens one case run in the workbench and sees it as one trace: the workflow steps in order, inside them each agent's steps, and inside those each model call and tool call with its timing. Text that is withheld from models today is also absent from the trace.

**Why this priority**: Traces explain a bad score, but scores come first. The audit log already holds the same facts for audit and replay; this adds a readable view.

**Independent Test**: Switch tracing on, run one development case with a scripted agent, and confirm one trace appears whose nesting and step count match the case's audit log entries, and that no withheld borrower text appears in it.

**Acceptance Scenarios**:

1. **Given** tracing is switched on, **When** a case runs, **Then** one trace for that case appears, with workflow steps, agent steps, model calls and tool calls nested in it.
2. **Given** tracing is not switched on (the default), **When** a case runs, **Then** nothing is sent to the workbench.
3. **Given** tracing is switched on and the workbench is down, **When** a case runs, **Then** the case completes with the same result as with tracing off, and a warning is logged that the trace was not delivered.

---

### Edge Cases

- The workbench is down or slow when tracing is on: the case is not stopped, not changed and not held up for more than a short bounded time; the trace is dropped and a warning is logged.
- The workbench is down when an evaluation run starts: the run refuses to start and says the workbench cannot be reached, because scores would have nowhere to go.
- A held-out case is run while tracing is on (for example by a reviewer in the UI): it is not traced to the workbench. Held-out cases never reach it by any path.
- A case is run through the borrower or reviewer screens (not by an evaluation run): with tracing on, it is traced like any other development case but carries no scores.
- The answer key changes after a run: earlier runs keep the scores they had; the dataset records which answer-key version it was built from.
- A run is interrupted part-way: the cases already scored keep their scores; the run is marked incomplete.
- Two runs use the same label: the second is refused, so a label always names exactly one run.
- An agent stop that the reviewer would re-run (spec 006): in an evaluation run, the case is scored as stopped; no automatic re-run happens.

## Requirements *(mandatory)*

### Functional Requirements

**Tracing**

- **FR-001**: Tracing MUST be off unless switched on in the environment settings. With it off, nothing is sent to the workbench.
- **FR-002**: With tracing on, each case run MUST appear as one trace containing the workflow steps, and within them the agent steps, model calls and tool calls, each with start time and duration.
- **FR-003**: A workbench failure (down, slow, error, refused) MUST NOT stop a case, change any stored result, finding, draft or audit entry, or delay a case by more than 2 seconds in total. The failure MUST be logged as a warning.
- **FR-004**: Any text withheld from models today (untrusted borrower text and bulky engine output) MUST also be withheld from traces.
- **FR-005**: Held-out cases MUST never be traced, uploaded or scored in the workbench, by any path.
- **FR-006**: The hash-chained audit log MUST remain the record of truth for audit and replay. Replay MUST NOT depend on the workbench, and tracing MUST NOT add, remove or reorder audit entries.

**Dataset and runs**

- **FR-007**: An evaluation command MUST load a fixed evaluation sample of development cases into the workbench as one dataset, with each case's expected results from the answer key (outcome, recommended option, findings, figures), and record the answer-key version and the sample used. The sample MUST be small enough that a run finishes in minutes, MUST be listed as data (not chosen at random), MUST cover approval, denial and incomplete-package outcomes, and MUST contain only development cases. A full run over all development cases is not required.
- **FR-008**: Only the evaluation command may read the answer key. The running workflow, its API and its tools MUST still be unable to open it.
- **FR-009**: An evaluation command MUST run the sample cases (or a chosen subset of them) through the real workflow under a label that is required and unique, and record per case: outcome match, recommended option match, findings match, figures match (naming any mismatched figures), each agent's result (completed or stop reason), and each agent's steps and time.
- **FR-010**: Scores MUST be exact comparisons with the answer key computed by code. No model may score or judge a result.
- **FR-011**: A run MUST record what it was run with: its label, the main and checker model names, the agent configuration version and the rule versions in effect.
- **FR-012**: An evaluation run MUST refuse to start if the workbench cannot be reached, and say so.
- **FR-013**: A case that fails or stops during a run MUST be scored as such; the run MUST continue with the next case and finish with totals that count it.

**Comparison and held-out**

- **FR-014**: Two runs over the same dataset MUST be comparable case by case in the workbench, showing which cases improved, regressed or did not change on each score.
- **FR-015**: Held-out evaluation MUST stay local, scored only by the existing local report, and its results MUST NOT be sent to the workbench.

**Settings and running**

- **FR-016**: The workbench address and access keys MUST come from the environment file, never from code or committed files.
- **FR-017**: The workbench MUST run on the developer's machine. No trace, dataset or score may be sent to any remote service.
- **FR-018**: The project documentation MUST say how to start and stop the workbench locally, how to switch tracing on, how to load the dataset, run an evaluation and compare two runs.

### Key Entities

- **Evaluation dataset**: the fixed evaluation sample of development cases with their expected results from the answer key, and the answer-key version and sample it was built from. Never contains a held-out case.
- **Evaluation run**: one pass over the dataset under a unique label, with the models, agent configuration version and rule versions used, a start and end time, and a complete or incomplete status.
- **Case score set**: for one case in one run, the outcome, option, findings and figures matches, each agent's result, steps and time.
- **Trace**: the readable record of one case run, nested by workflow step, agent step, model call and tool call. A view, not a record of truth.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A developer can start an evaluation run with one command and, when it ends, see per-case scores for every case in the sample (100% of cases scored or marked failed).
- **SC-007**: A default evaluation run with the local model finishes in under 10 minutes on the developer's machine.
- **SC-002**: A developer can identify every case whose outcome changed between two runs in under 2 minutes, without writing a query.
- **SC-003**: With the workbench stopped and tracing on, a case gives the same stored result as with tracing off, and takes no more than 2 seconds longer.
- **SC-004**: Zero held-out cases appear in the workbench after a full evaluation run with tracing on (checked by listing everything the workbench holds).
- **SC-005**: On a fixed set of cases with known answers, the scores equal the expected comparison with the answer key for 100% of cases.
- **SC-006**: With tracing off (the default), no network connection is made to the workbench address during a case run.

## Constitution Check (called out as the user asked)

- **Principle VI (tested against the answer key; held-out never used for tuning; no unrun results)**: served by FR-005, FR-008, FR-010 and FR-015. Only development cases go to the workbench, so nothing a developer sees there can come from the held-out set. Reports of evaluation results MUST say which runs were actually made.
- **Principle V (auditable)**: unchanged; FR-006 keeps the audit log as the record of truth.
- **Principle III (documents are data)**: FR-004 keeps withheld text out of traces.
- **Principle VII (keep it simple; no service without a stated need)**: Langfuse is a new local service with its own containers. The stated need is the owner's requirement for repeatable, comparable, case-by-case agent evaluation, which the existing report cannot give. **This needs either a justification recorded in the plan (as was done for the MCP server before the v1.2.0 amendment) or a constitution amendment naming the evaluation workbench.** The plan must say which, and the owner decides.
- **Technical Constraints (local only)**: met by FR-017; the workbench runs on the developer's machine.
- **Principles I, II and IV**: not affected. The workbench cannot approve, deny, change or send anything.

## Assumptions

- The workbench is a self-hosted Langfuse instance that the developer starts locally in containers. Docker is not installed on this machine; Podman 6 is, and the owner has set its machine to 4 CPUs and 8 GB memory.
- The owner does not need full runs over all development cases. A run covers a fixed sample of about six cases; at roughly half a minute to a minute per case with the local model (one case measured in spec 006, not a rate), a run takes a few minutes.
- The Langfuse Python client must work on Python 3.14, the project's version. This is to be verified in the plan, not assumed.
- The development and held-out split is the one the answer key already records for each case.
- The evaluation command runs cases with the real model by default; the tests use scripted agents so they do not need a model or the workbench.
- The existing local report (`scripts/agent_report.py`) stays and keeps working without the workbench.
- Reviewer and borrower use is unchanged; tracing is a developer setting.
- Testing stays lite: a few focused checks for tracing off by default, a workbench outage not affecting a case, held-out cases never reaching the workbench, and scorers matching the answer key on known cases. No result is reported that was not run.

## Out of Scope

- Hosted Langfuse, LangSmith or any remote evaluation service.
- Model-as-judge scoring.
- Prompt management or prompt versioning inside the workbench.
- Changes to the agents, rules, calculators or workflow behaviour.
- Production deployment, multi-user access and real authentication for the workbench.
