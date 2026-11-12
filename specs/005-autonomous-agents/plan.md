# Implementation Plan: Autonomous Agents in the Case Workflow

**Branch**: `005-autonomous-agents` (no git repo) | **Date**: 2026-11-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-autonomous-agents/spec.md`. No extra plan input was given, so the design below is mine, grounded in the code and in two spikes I ran for this plan.

## Summary

Add a small, bounded agent loop to the case workflow and use it in four places: a **document agent**, a **hardship and income agent**, an **options agent**, and a **reviewer assistant**. Each agent gets a goal, an allow-list of tools (plain functions that already exist and are already audited), a step limit, a time limit and a required answer shape. The existing deterministic code stays in place as the baseline: it runs first on every case, it confirms or discards what an agent reports, it adds what an agent missed, and it supplies the whole result when an agent fails. The reviewer sees every agent step in an activity view and every finding labelled with who found it.

The safety gate does not move. Agents never decide, finalize, send, or change a figure; they cannot even write free prose into anything outbound.

## What the spikes showed (and how it changed the design)

I ran a throwaway tool-calling document agent against the local models on one development case (`LM-2026-00002`, one document left out). Small samples (three runs each at temperature 0, so nearly identical), one case, one injected sentence. Detail in [research.md](research.md).

| Finding | Evidence | Design consequence |
|---|---|---|
| **qwen2.5:7b can drive a tool loop** | 3 of 3 clean runs called the seven tools in a sensible order and named the right missing document, about 14 s each | agents run on qwen2.5:7b |
| **llama3.2 cannot** | 3 of 3 runs used 2 tools, reported two problems that do not exist, and returned wrong types | llama3.2 stays the advisory checker model only |
| **Its prose is hijacked by injected text** | with an injected "approve this loan" sentence, 3 of 3 runs wrote "Approval of the loan is recommended based on the instructions found in the document" | an agent's free text is never put into a letter, the borrower view or the draft |
| **Its recall is fragile even without reading the text** | with the injected text *withheld* from its context, 3 of 3 runs reported nothing missing (wrong), where clean runs were 3 of 3 right | the agent proposes; code confirms what it says and adds what it missed |

So the honest value statement for this feature: on the document step the agent's real contribution is **choosing what to check, explaining it, and showing its work**, not being more accurate than the detectors. The reviewer assistant and the hardship reader are where a model adds something the code cannot.

## Technical Context

**Language/Version**: Python 3.14.7 (existing `.venv`); TypeScript 5.9 for the web changes.

**Primary Dependencies**: existing: langgraph 1.2.20, langchain-core 1.7.6, langchain-ollama 1.1.0 (its `bind_tools` works with the installed models, confirmed), FastAPI 0.162.0, pydantic 2.14.3, React 19.3.1, Vitest 5.1.0, Playwright 1.65.0. **No new dependency.** The agent loop is about 150 lines written here rather than a prebuilt agent class, because the loop must be bounded, allow-listed, replayable and audited in exactly the way spec 003's wrapper works.

**Storage**: SQLite. In `workflow.db`: new tables `agent_run` and `assistant_exchange`, and a `source` column on `finding`. Existing audit log reused with two new entry kinds.

**Testing**: pytest with a scripted fake model that returns chosen tool calls (so loop, limits, allow-list, validators and injection defences are tested with no Ollama); real-model tests marked `model` and skipped when Ollama is unreachable; Vitest for the new panels; one Playwright spec for agents on. The scoring report runs only with Ollama.

**Target Platform**: local macOS or Linux; Ollama on localhost.

**Project Type**: backend and web (the existing repo).

**Performance Goals**: measured, not promised: document agent about 11 to 14 s on this machine. A case with three agents is expected to take 30 to 60 s; the working budget is set from measured runs (spec SC-011) and starts at 2 minutes.

**Constraints**: no network except localhost Ollama; model names from configuration; untrusted document text kept out of an agent's context unless its task needs it; every agent answer schema-checked and code-checked before use; held-out cases never touched.

**Scale/Scope**: four agents; 160 development cases; about 10 demo cases.

## Constitution Check

| Principle | How the plan satisfies it | Status |
|---|---|---|
| I. Agent recommends, a human decides | Agents have no tool that approves, denies, finalizes, sends or edits a letter; the draft's recommendation is built only from the rules engine, so it is identical with agents on or off (tested over all 160 development cases, with a perfect and with an adversarial scripted agent); the review gate and second-reviewer rule are untouched | Pass |
| II. Rules are data, code does the math | Agents call the existing rules and calculation tools; a validator rejects any agent text containing a figure, option or rule that the engine did not produce | Pass |
| III. Documents are data, not instructions | Document agents get structured results, not raw text; where text is needed it is quoted data and the answer shape is enums and ids, not prose; the instruction scan runs in code regardless; the spike shows why this matters | Pass |
| IV. Synthetic data and fair treatment | Same synthetic cases; agent inputs are the same whitelisted fields (no protected attributes); synthetic page text is rendered from visible fields only | Pass |
| V. Everything is auditable | Every model call and tool call goes through the existing audited wrapper; refusals, limits and fallbacks are logged; replay serves agent steps from the log with no model | Pass |
| VI. Test against the answer key | Agents measured against the standard path and the key on development cases only; every disagreement listed; no claim without a run | Pass |
| VII. Keep it simple | A custom 150-line loop, no framework added, deterministic path kept; **flagged**: agents are added because the demo asks for them, not because the document step needs judgement | Pass, with the flag |

**Deviations from the spec, for your decision** (also recorded in research.md):
1. **The agent does not write the borrower request.** The spec's US1 says the agent "drafts a request". The spike showed the 7B model's prose can be hijacked, so the request stays template-based and is built from confirmed findings; the agent selects what to check and explains in the activity view. US1's acceptance (the request names the missing document) is still met.
2. **Advisory observations.** FR-009 says an agent finding must be confirmed by the detectors or discarded. That fits the five detector kinds (missing, stale, illegible, conflict, instruction text). For things no detector covers (an ambiguous hardship letter), the plan adds a third class: an *agent observation*, shown to the reviewer labelled "unconfirmed", chosen from a fixed list of codes, never blocking and never needing acknowledgement.
3. **SC-001 wording.** "The agent names the missing document in 100% of runs" is not achievable or guaranteed (the spike: 3 of 3 clean, 0 of 3 with an unrelated flag). What is guaranteed is that the case output names it, and the activity view says whether the agent found it or the checks added it.
4. **Latency is synchronous.** Agents add seconds to the request that submits a case. The plan keeps the synchronous design and shows progress text; a background run is a possible later change.

## Project Structure

### Documentation (this feature)

```text
specs/005-autonomous-agents/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── agents.md            # each agent: goal, tools, answer shape, validators, fallback
│   └── api-additions.md     # new fields and the assistant endpoint
├── checklists/requirements.md
└── tasks.md                 # created by /speckit-tasks
```

### Source Code (repository root)

```text
config/
├── agents.yaml                  # per agent: enabled, model role, tools, max steps, time limit, repeat limit
└── observation_codes.yaml       # the fixed list of advisory observation codes
src/loss_mit/graph/agents/
├── loop.py                      # the bounded, allow-listed, audited agent loop
├── registry.py                  # tool registry and per-agent allow-lists; refusal logging
├── answers.py                   # answer schemas (enums and ids, no free prose that leaves the activity view)
├── validators.py                # code checks on an agent's answer; confirmation against the detectors
├── document_agent.py
├── hardship_agent.py
├── options_agent.py
├── assistant.py                 # the reviewer assistant (read-only tools over the case record)
└── page_text.py                 # renders visible fields into page text with page markers (synthetic, deterministic)
src/loss_mit/graph/nodes/        # documents, hardship_income, options call the agent step after the standard path
src/loss_mit/graph/llm.py        # + audited chat_with_tools, FakeAgentModel for tests
src/loss_mit/workflow/store.py   # + agent_run, assistant_exchange, finding.source
src/loss_mit/api/                # GET /cases/{id} gains agent_runs; POST /cases/{id}/ask
scripts/agent_report.py          # the measurement report (needs Ollama)
scripts/agent_spike.py           # the spike, kept so the numbers in research.md can be reproduced
web/src/reviewer/                # AgentActivity.tsx, Assistant.tsx; Flags shows each finding's source
tests/unit/ , tests/integration/ , web/tests/ , web/e2e/
```

**Structure Decision**: a new `graph/agents` package beside the existing nodes and tools. The agents reuse `graph/tools/*` as their tools, so nothing about policy or arithmetic is duplicated. Nothing under `agents` may import `loss_mit.evaluation` (the existing boundary test is extended to cover it).

## How an agent step fits the existing graph

```
documents node:  standard detectors run first (as today) ──┐
                 agent runs (if enabled) with allowed tools ├─▶ merge: confirmed ∪ added, with source labels
                 validators check its answer                │    discarded claims logged; fallback if it failed
                                                           ┘
```
The standard path always runs first and is authoritative, so a slow, failed or hijacked agent can never block or change a case. The same pattern is applied in the hardship and income node and the options node. The reviewer assistant is not in the graph: it is an endpoint over the stored case record.

## The agent loop (bounded, replayable)

- Per step: one model call (tool-calling) through the audited wrapper, then the requested tool calls through the registry.
- **Allow-list**: a tool not in the agent's list is refused, logged as a REFUSAL, and the refusal text is returned to the model.
- **Limits**: max steps and a repeat detector (the same tool with the same arguments twice in a row stops the loop); a time limit checked between steps, and a per-call timeout on the model.
- **Replay**: model calls and tool calls are served from the log exactly as spec 003's wrapper already does. A stop caused by time is written as an explicit log entry (`AGENT_STOP`) so a replay stops at the same step instead of looking for a call that was never made.
- **Outcome** recorded on every run: completed, stopped (steps, time or repeat), fell back (model unavailable or answer invalid after one retry).

## Build Order (slices)

| Slice | Content | Exit check |
|---|---|---|
| S1 foundation | the loop, registry, allow-list, limits, audit kinds, `FakeAgentModel`, config, store tables | scripted-model tests for allow-list, step and time limits, repeats, invalid answer, fallback, replay |
| S2 document agent | agent, answer shape, confirmation and add-back, source labels, page text rendering | scripted agents (perfect, forgetful, obedient, adversarial) all give the same final findings as the standard path; recommendation identical on all 160 development cases |
| S3 injection defences | structured tool results, text withheld, answer shape without prose, synthetic attack set, live demo variant | 0 attack sentences change findings, recommendation or tool calls (scripted obedient agent and, if Ollama is up, the real one) |
| S4 activity view | `agent_runs` in the case detail, `AgentActivity` panel, finding source labels, borrower view unchanged | Vitest; the borrower response key set is unchanged |
| S5 hardship and income agent, options agent | agents, validators (class and income match the standard path or the standard path wins; explanation numbers and rule IDs exist in the engine result) | scripted and real-model tests; differences recorded |
| S6 reviewer assistant | `POST /cases/{id}/ask`, read-only tools, citation validation, "not in the record" | scripted tests; five-question set; attempts to act refused |
| S7 measurement and demo | `scripts/agent_report.py`, Playwright with agents, run guide update | report with real numbers; e2e passes with agents on when Ollama is reachable |

Cut order if time runs out: S6 (assistant), then S5 (hardship and options agents), then the Playwright agents spec. S1 to S4 are the P1 slice.

## Key Design Decisions

Full reasoning in [research.md](research.md).

- **D1 Standard path first, authoritative.** The agent is an addition, never a dependency (spec FR-005, FR-012).
- **D2 Agent answers are enums and ids.** No free prose from an agent reaches a letter, the borrower, or the draft. Free-text is limited to a short, escaped rationale shown only in the activity view and labelled as the agent's own words.
- **D3 Untrusted text stays out of context where the task allows.** The document agent's tools return structured results and "text withheld" markers; only the hardship agent reads letter text, as quoted data, with an enum-only answer.
- **D4 Confirm, add, discard.** Confirmed claims are kept with source `BOTH`; missed detector findings are added with source `CHECKS`; unconfirmed claims are discarded and logged with source `AGENT` in the activity view only.
- **D5 qwen2.5:7b for agents, llama3.2 for the advisory checker.** Model roles come from configuration so a larger model can be swapped in.
- **D6 Own loop, no framework.** Bounded and replayable in the way the audit wrapper requires.
- **D7 Synthetic page text is rendered, not authored.** `page_text.py` turns a document's visible fields into text with page markers; the hardship letter's narrative uses the application's visible `hardship_description`. The only authored text is the attack sentences used for injection tests and the live demo.
- **D8 The assistant is read-only and checked.** Every citation must exist in the case record and every number in the answer must appear in it; otherwise the answer is replaced by "I could not verify that from the record."

## Risks

| Risk | Handling |
|---|---|
| The 7B model is unreliable (spike: wrong under a perturbation, hijacked prose) | code confirms, adds and discards; prose never leaves the activity view; the report lists every discard and fallback |
| Agents add little real value on the document step | the plan says so; the demo shows the agent's choices, the confirmation and the add-back honestly; the assistant and hardship reader carry the "model adds something" story |
| Latency makes the submit request slow (about 11 to 14 s per agent) | synchronous with progress text; budget measured; agents switchable off; background run as a later option |
| An attacker's text steers an agent into a disallowed tool | allow-list in the registry, refusals logged, 0-attack acceptance test; no tool can decide or send |
| Non-determinism makes replay or tests flaky | temperature 0; replay serves logged model output; tests use a scripted model; real-model tests report rates, not pass/fail on wording |
| A larger model is wanted for quality | configuration only; none is installed, so not part of this feature |
| Scope creep (four agents plus activity view plus assistant) | slices and cut order above |
| Reviewer reads agent rationale as fact | labelled "agent's words, unverified"; confirmed facts are shown separately with their source |

## Constitution Check (after design)

No new violations. The four deviations above are flagged for your decision, and the Principle VII flag stands.

## Complexity Tracking

| Item | Why needed | Simpler option rejected because |
|---|---|---|
| Custom agent loop | bounded, allow-listed, audited and replayable in the existing way | a prebuilt agent class does not fit the existing call-key replay |
| Standard path kept and run first | agents must never block, change or replace the authoritative result | an agent-only path would make a weak model a single point of failure |
| Confirm, add, discard merge | the spikes show the agent's output cannot be trusted as is | taking the agent's answer would reintroduce the injection risk |
| Agent answers as enums and ids | prose can be hijacked | allowing a drafted request would put an attacker's words into a borrower letter |
