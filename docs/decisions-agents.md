# Decisions: autonomous agents (spec 005)

Written 2026-11-07 while implementing `specs/005-autonomous-agents`. Each entry says what was chosen, why, and what is not
established. Real numbers are in `specs/005-autonomous-agents/test-run.md` and `agent-report.md`.

## D1. The standard path runs first and stays authoritative
Every agent runs after the deterministic detectors and the rules engine have produced their result. An agent can label, add
to the trace, or be discarded; it cannot create a finding, change a figure or move the recommendation. With agents on or off,
status, outcome, recommended option, figures, rule references, eligible options and findings were identical in all 640
comparisons over the 160 development cases (four scripted agent behaviours). Why: the spike showed the model is right when
the input is clean and wrong when it is not, so correctness cannot depend on it.

## D2. Confirm, add, discard
The document agent's claims are compared with the detectors: a claim they also make is confirmed (source BOTH); a finding they
make that the agent missed is added (source CHECKS, "missed by the agent"); a claim they do not make is discarded and shown
only in the activity view. The reviewer sees who found each finding.

## D3. Answers are enums and ids, not prose
Agent answer shapes (`answers.py`) have no free-text field that reaches a letter, the borrower view or the draft; extra fields
make an answer invalid (one retry, then fallback). The options agent's explanations are kept only if every option, rule ID,
outcome and number matches the rules engine's result; otherwise a templated sentence is used. Advisory observations use fixed
sentences keyed by a code (`config/observation_codes.yaml`); an unknown code is dropped.

## D4. The document agent never sees raw document text
The scan tool returns "text withheld". In the spike the model followed an injected sentence whether or not it was visible,
so hiding it is not a cure: the cure is D1 and D2. Hiding it removes the easiest path.

## D5. A small hand-written loop, no framework
`graph/agents/loop.py` is about 130 lines: one tool-calling model call per step, an allow-list per agent (a refused call is
logged), a step limit, a repeat detector, a time limit (written to the log as `AGENT_STOP` so a replay stops at the same step),
and a schema-checked answer. Why: the safety properties are the product here and are easier to test in code I can read in
one sitting. Replay serves model and tool calls from the audit log, as in spec 003.

## D6. qwen2.5:7b for the agents; llama3.2 stays the advisory checker
In the spike, qwen2.5:7b used the tools and was right on the clean case; llama3.2 skipped the tools and reported nothing.
The specific wrong answers from llama3.2 did not reproduce between sessions, so only "skips the tools" is a finding.
Spike runs were 3 near-identical runs at temperature 0 on one case: this is a reason for a choice, not a measurement.

## D7. Reviewer assistant is read-only and its text is checked narrowly
Seven read-only tools over a snapshot of the case record (no letters, no checker words, no borrower text, no finding detail).
A request to approve, change, clear or send gets a fixed sentence without asking the model. An answer is shown as verified
only if each citation resolves in the record, each number is in the record, and any decision word ("approve", "finalize",
"waive", "send") is in the record. A real-model run (attack sentence inside the question) first produced "the loan can be
approved" with resolving sources, which is why the decision-word check exists. **Not established:** the checks do not prove
every sentence; a model can still word a true citation around a wrong statement. The panel says so.

## D8. Replay only re-runs the agents that ran
Replay now enables an agent only if the log holds a step for it (and ignores assistant questions, which are not part of the
case). Found when an assistant-only run could not be replayed against a configuration with every agent on.

## What is not established
- Agent accuracy beyond the sample sizes in `agent-report.md`. Real-model runs are small and at temperature 0.
- The options agent fell back to the standard explanations in 3 of 8 real-model runs (invalid answers), so its value is
  unproven; the safety property (no figure or rule ID from the model) is what the tests show.
- The injection patterns were tuned on the synthetic attack set and are a regression set, informed earlier by held-out
  sentences; they are a floor.
- Latency is synchronous: a case with all agents takes tens of seconds on this machine.

# Decisions: agent-only processing with MCP tools (spec 006)

## The agents are the only path
The documents, hardship and income, and options steps no longer run a plain-code pass first. The owner chose this; constitution v1.2.0 was amended to allow it (deterministic code stays as the tools behind the agents). **What it costs:** an agent that fails stops the case, and there is no baseline to compare the agents with.

## Results come from the evidence ledger, not from the model's words
The loop keeps the full result of every tool call. An answer is accepted only if every claim is supported by it (`claims.py`) and the agent called the tools that bear on the answer. Findings, the income figure and the draft are built from the ledger. This is what keeps principles II and III true without a standard path. **Limit:** the check proves support from tool results, not that the agent's prose is good.

## A failed agent stops the case; a re-run resumes it
Model unreachable, tools unreachable, step, time or repeat limit, invalid answer, or an unsupported answer (after one retry) all end in `AGENT_STOPPED` with a reason. The graph pauses (an interrupt, like waiting for documents) and the re-run action resumes it at the step that stopped. Earlier results are kept and every attempt stays in the history. The case never reaches review with a hole in it.

## The tool server is read-only and separate
It is a separate local process (streamable HTTP, loopback) that opens the workflow and case databases read-only, so "no tool can approve, send or change anything" is structural. The client adds `case_id` and `run_no` to every call; a model cannot name another case. `python -m loss_mit.serve` starts both processes.

## Untrusted text stays out of the model's view
Tool results hold raw instruction text, conflicting values and the full engine output under keys that start with an underscore. The client removes them before a result goes to a model, keeps them in the ledger and the audit log, and the node reads them to write the reviewer's flag. **Deviation from the spec's wording:** the raw text does reach the API process inside the tool result; it never reaches the model.

## Results are JSON objects
A list result is returned as `{"items": [...]}` because the SDK splits a list into several content blocks and drops an empty one.

## Old logs are readable but not replayable
Replay re-runs the graph against the log; the graph that wrote pre-006 logs no longer exists. The spec asked for both; only reading is kept.

## Tests
The shared test fixture gives every service a scripted agent model and an in-memory tool server, so most tests run unchanged. Tests that only compared agents with the removed path were deleted; a few were added for the stopped state, the tool boundary and replay without a server. A bug found on the way: the in-process server inherited the caller's audit scope and logged its inner functions; the client now isolates it.
