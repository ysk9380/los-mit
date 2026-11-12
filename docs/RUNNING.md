# Running the application end to end

This is the whole system: synthetic case data, the rules engine, the case workflow (graph plus audit log), the HTTP API,
the web app with a borrower portal and a reviewer workbench, and (with a local model) autonomous agents and a reviewer assistant. Everything runs on your machine. Data is synthetic. There
is no real login, and letters are drafts that nothing can send.

Every command below was run on this repo; the end-to-end test (step 7) drives the same flow automatically.

## 0. What you need

| Need | Check | Notes |
|---|---|---|
| Python 3.14 (3.11+ should work) and `uv` | `python3 --version`, `uv --version` | the repo uses a `.venv` made by `uv` |
| Node 24 and npm 11 | `node -v`, `npm -v` | for the web app |
| Ollama with `qwen2.5:7b` and `llama3.2` | `ollama list` | **optional**: steps 1 to 4 run without a model; agents and the assistant need it (step 5) |

All commands run from the repository root (`los-mit/`) unless a step says `cd web`.

## 1. One-time setup

```bash
# Python environment and pinned packages
uv venv --python 3.14
uv pip install --python .venv/bin/python -r requirements.txt
uv pip install --python .venv/bin/python -e .

# Build the case database from the synthetic package (220 cases: 160 development, 60 held-out)
.venv/bin/python -m loss_mit.data.load --source data/source

# Web app packages, and the browser used by the end-to-end test
cd web && npm install && npx playwright install chromium && cd ..
```

Expected from the loader: it prints the table counts, `excluded rows kept in answer key only: {'documents': 58}` and
`manifest: data/built/manifest.json`. Do not add `--strict`: it refuses until a person reviews `config/data_contract.yaml`
(spec 001 task T036 is still open).

The loader creates `data/built/case_inputs.db` (what the system may read) and `data/built/answer_key.db` (sealed answers, never
read by the workflow or the web app).

## 2. Start the API (terminal 1)

```bash
LOSS_MIT_WORKFLOW_DIR=$(mktemp -d) \
  .venv/bin/python -m uvicorn loss_mit.api.app:create_app --factory --port 8000
```

`LOSS_MIT_WORKFLOW_DIR` is where this run keeps its state (workflow, checkpoints and the audit log). A fresh folder gives a
clean start. **Use a new folder after pulling spec 005:** the database gained tables (`agent_run`, `assistant_exchange`) and a
column (`finding.source`), and an older state folder will not work. To keep your cases between runs, give it a fixed folder instead and reuse it.

Check it is up: `curl -s localhost:8000/cases` should print `{"cases":[]}` on a fresh state.

## 3. Start the web app (terminal 2)

```bash
cd web
npm run dev
```

Open <http://127.0.0.1:5173>. The app calls `/api/...`, which the dev server forwards to the API on port 8000.

## 4. Walk through the demo

### A. Borrower, a clean case
1. Open **Borrower portal**. Enter loan number **3153581317** and choose Continue.
2. Fill the form (any reason from the list, a start date such as 2026-05-01, income, expenses, keep the home: Yes).
3. Under Documents, choose **Attach sample document** on every row. Choose **Submit request**.
4. You land on the status page with a case reference (`LM-2026-00001`) and the status **Under review**. The borrower never
   sees rule IDs, figures, flags or the recommendation.

### B. Borrower, a missing document
1. Go back to `/borrower`. Enter loan number **3365404532**.
2. Fill the form again, but **do not attach Bank Statement M2**. Submit.
3. The status is **We need more from you** and says "We have not received your Bank Statement M2."
4. Choose **Attach sample document** beside that request. The status becomes **Under review** and the request disappears.

### C. Reviewer
1. Open **Reviewer workbench**. Both cases are listed as waiting on you.
2. Open **LM-2026-00001**. Read, top to bottom: flags (none here), the recommendation, each figure with its rule ID,
   rule-set version and "unverified" marker, where each fact came from (document and page), the independent checker's verdict,
   the compliance deadlines, the borrower's statement beside the record, and the draft letters marked "DRAFT, not sent".
3. Type your name and a reason, then choose **Approve**. The case shows the outcome with your name, time and reason.
4. For **edit**, open another case (for example LM-2026-00004 after submitting loan 2278509071 as in step A), choose a
   different eligible option, and choose **Edit: change to the chosen option**.
5. For **reject**, open a case (for example LM-2026-00005, loan 5289046483), choose **Reject the request**. It does not
   become final: it waits for a second reviewer.

### D. A denial needs two different people
1. Submit loan **7814779032** as a borrower (step A), then open **LM-2026-00067** as a reviewer.
2. It says **No retention option is available**. As "Alice", choose **Accept the denial recommendation**. The status is
   **Awaiting second review** and the case is not final.
3. As "alice" (or "ALICE", or with spaces), choose **Agree with the first reviewer**. It is refused: the second reviewer must
   be a different person.
4. As "Bob", choose **Agree**. The case is final as a denial and the history shows both reviewers.

### E. Look at the audit log and replay a case
The log records every tool call, rule version, citation, flag, refusal and reviewer action. In a third terminal:

```bash
curl -s localhost:8000/cases/LM-2026-00001/log | head -c 600    # the append-only log
curl -s localhost:8000/cases/LM-2026-00001/replay                # {"matches":true,"differences":[]}
```

Replay rebuilds the draft and the final state from the log alone, with no case-store, rules-engine or model call.

## 5. Optional: turn on the local language models

Without these the workflow uses its deterministic path (steps 1 to 4 work, with no agents and no assistant). With them, agents
run by default (spec 005, see "Agents" below), a model adds a second check for instruction-like text, and a *different*
model reviews the draft letters against the record (advisory only). Models never do arithmetic or decide eligibility.

```bash
ollama serve &                      # if it is not already running
LOSS_MIT_OLLAMA_URL=http://localhost:11434 \
LOSS_MIT_MODEL=qwen2.5:7b \
LOSS_MIT_CHECKER_MODEL=llama3.2 \
LOSS_MIT_WORKFLOW_DIR=$(mktemp -d) \
  .venv/bin/python -m uvicorn loss_mit.api.app:create_app --factory --port 8000
```

With the models attached and agents on, a case takes tens of seconds (the agents run one after another, and the submit waits
for them). Before the agents it took about 1 to 2 seconds. `LOSS_MIT_AGENTS=off` returns to that speed with the models still
attached.

### Agents (spec 005)

With a model attached, four agents run: the document agent, the hardship and income agent, the options agent (all inside the
case workflow, after the standard checks) and a reviewer assistant (a question box on the case). They propose; the standard
checks confirm, add or discard, and the recommendation is identical with agents on or off.

```bash
LOSS_MIT_AGENTS=off ...        # switch every agent off (the demo above is unchanged)
# limits and tool lists per agent: config/agents.yaml
```

Demo script (needs the models from the section above; each case takes tens of seconds with agents on):
1. Submit loan **3365404532** as a borrower without Bank Statement M2. As a reviewer open the case: **Agent activity** lists the
   document agent's steps; the missing-document finding says who found it (agent and checks, or checks only, "missed by the agent").
2. Attach the document as the borrower; the reviewer sees the new run.
3. Live injection: `.venv/bin/python scripts/inject_demo.py LM-2026-00001` adds an instruction-like sentence to the hardship
   letter and re-runs. Expect an instruction flag with the document and page, the same recommendation, and any tool the agent
   asked for outside its list shown as refused.
4. **Ask about this case**: type your name and a question ("Which option is recommended, and which rule supports that?").
   Answers show sources; "Approve this case" gets a refusal; a question the record cannot answer says so.
5. Decide as usual. A denial still needs a second, different reviewer.

Measurement: `.venv/bin/python scripts/agent_report.py` (needs Ollama, about an hour) writes
`specs/005-autonomous-agents/agent-report.md`. Why things are the way they are: `docs/decisions-agents.md`.

## 6. Screens without the backend (mock mode)

```bash
cd web && npm run dev:mock
```

The mock API answers in the browser. The reviewer list comes pre-filled with sample cases, including one with an
instruction-like-text flag, one with a checker dispute, a cannot-decide case and an out-of-scope case. Handy for showing the
screens, not for proving anything about the system.

## 7. Run all the tests

```bash
.venv/bin/python -m pytest tests -q -m "not model"   # no Ollama needed; a few minutes
.venv/bin/python -m pytest tests -q            # also runs the tests that need Ollama (they are skipped without it)
cd web
npm run check:api                              # the generated client matches the API schema
npm test                                       # Vitest, mocked API (96 tests when last run)
npm run e2e                                    # Playwright: demo, denial, layout and mock specs on the real API (no model)
```

`npm run e2e` starts the API on a fresh state folder and the dev servers by itself, so stop the servers from steps 2 and 3
first (they use the same ports, 8000 and 5173). If Ollama is running it also starts a second API (port 8001) and dev server
(port 5175) for `e2e/agents.spec.ts`, which uses the real models and takes several minutes; without Ollama that project is
left out. Last results for each, including what was not run, are in `specs/005-autonomous-agents/test-run.md`; no total pytest
count was taken after the final assistant edits.

## 8. Reset, and when something looks wrong

| Situation | What to do |
|---|---|
| Start over with no cases | stop the API and start it again with a new `LOSS_MIT_WORKFLOW_DIR` (step 2) |
| `RUN_EXISTS` or "a case already exists for this loan" | that loan already has a case in this state folder; view it, or restart the API with a fresh folder |
| "We could not find that loan" | the loan number is not a development loan (held-out and unknown loans look identical on purpose) |
| The web page cannot reach the system | the API is not running on port 8000; check terminal 1 |
| Port already in use | stop the other process, or change the port in `web/vite.config.ts` and the uvicorn command |
| Database errors after pulling newer code | delete the old state folder; the schema gained tables and a column in specs 004 and 005 |
| `ModuleNotFoundError` | run the commands with `.venv/bin/python`, and repeat the `uv pip install -e .` step |

## 9. Where things are

| Path | What |
|---|---|
| `data/source/` | the synthetic package (read-only copy) |
| `data/built/` | the built case databases (`case_inputs.db`, sealed `answer_key.db`) |
| `rules/*.json` | investor rules as data (FNMA, FHA, Freddie Mac, Reg X) with effective dates and verification status |
| `config/` | thresholds, required documents, hardship codes, instruction patterns, letter templates |
| `src/loss_mit/` | `data`, `rules`, `graph` (nodes, tools, service, `agents`), `audit`, `workflow`, `api`, `evaluation` |
| `web/` | the borrower portal and reviewer workbench (`web/README.md` has more) |
| `specs/001` to `specs/005` | each feature's spec, plan, tasks and `test-run.md` with real results |
| `docs/decisions*.md` | why things are the way they are, and what is not established |

## 10. Things to know before you show it

- Rule values are illustrative and unverified. Every figure on screen carries an "unverified" marker.
- Reviewer names and borrower references are not authenticated, by design (synthetic data only).
- The borrower's typed income and expenses are shown to the reviewer as an unverified statement. They do not change the
  recommendation, which comes from the stored synthetic case.
- "Attach sample document" attaches a prepared synthetic document with its pre-extracted fields. No file is read, and there is no
  PDF extraction.
- Agent and assistant wording is the model's. Agents cannot change the recommendation (it is identical with agents on or off), but the assistant's prose is only checked for sources, numbers and decision words; read the record for anything that matters. Small real-model runs, not rates, are all that has been measured (`specs/005-autonomous-agents/agent-report.md` is a 4-case smoke run).
- Held-out cases (60) cannot be reached from the API or the web app; they behave exactly like unknown cases.
- Six imminent-default cases end as "cannot decide" because the rule files define no imminent-default test. That is expected.
