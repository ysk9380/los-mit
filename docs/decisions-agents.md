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
