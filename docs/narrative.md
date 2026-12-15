# Demo narrative: Agentic Loss Mitigation

A talk track for the capstone presentation, slide by slide, with the live demo script for slide 4.

**How to use this file**
- Each slide has three parts: **Say** is the spoken story, **Show** is what goes on the slide or screen, and **Proof** is where each claim can be checked.
- Text in `[brackets]` is for the team to fill in. Fill it only with numbers that were actually measured or that the business owner agreed to (constitution, Principle VI: never claim a result that was not run).
- Suggested timing: about 25 minutes plus questions. Slides 1 to 3 take 8 minutes, the demo takes 10, and slides 5 to 7 take 7.

**The story in one sentence:** *Servicers have to evaluate every borrower who asks for help within strict regulatory deadlines. We built an agentic assistant that prepares the whole evaluation in minutes. It shows every figure with its rule, version and document page, never decides on its own, and can be replayed for an auditor.*

---

## Slide 1: Capstone project overview

**Say**

> "When a homeowner falls behind on a mortgage, the servicer has to work through loss mitigation before anything else. It collects the hardship application and documents, checks they are complete and current, works out income, and tests the borrower against the investor's rules: Fannie Mae, Freddie Mac or FHA. Then it picks a workout such as a repayment plan, a deferral, a partial claim or a modification, and sends a letter.
>
> Today that is mostly manual. An analyst reads documents, rekeys figures into spreadsheets, looks up investor guides, and writes the letter. Regulation X puts a clock on it: once an application is complete, the servicer must evaluate it within 30 days, and it must not move toward foreclosure while the evaluation is pending. Errors are compliance findings, and delays cost the borrower their home and the servicer money.
>
> Our project: an agentic system that takes a request from intake to a draft decision a human reviewer can approve in one sitting."

**Show**
- **Business problem:** manual, slow, error-prone evaluation under regulatory deadlines.
- **Objectives:**
  1. Prepare a complete, cited evaluation automatically.
  2. Keep a human as the decision maker.
  3. Make every case auditable and replayable.
  4. Measure the agents against an answer key.
- **Scope:**
  - Fannie Mae as the core investor, FHA second, Freddie Mac rules also loaded.
  - Retention options only.
  - 220 synthetic cases: 160 for development and 60 held out for final scoring.
  - Out of scope: real borrower data, sending letters, short sale or deed-in-lieu, bankruptcy and foreclosure processing.
- **Expected outcomes:**
  - A borrower portal and a reviewer workbench.
  - Draft decisions that cite rule ID, rule version and document page.
  - A tamper-evident audit log with replay.
  - A repeatable evaluation.

**Proof:** `.specify/memory/constitution.md` (scope and principles); `specs/001-case-data-store/spec.md` (220 cases, the 160/60 split).

---

## Slide 2: Business value and ROI

This slide is where the consulting mindset is judged. Tell it as **problem, then how we scoped it, then value, then how it is measured**.

**Say: how we scoped it**

> "We didn't start with 'let's add AI'. We started by listing what the business can't compromise on, and wrote it down as a project constitution before any code:
> - A human decides; denials need two people.
> - Investor rules are data and the math is code. The model never computes a figure or decides eligibility.
> - Document text is data, never instructions.
> - Synthetic data only.
> - Everything is auditable.
> - We test against an answer key and never claim a result we didn't run.
>
> Those six lines decided most of the architecture. Then we cut the idea into seven specs. Each one could be tested on its own and delivered value on its own: data store, rules engine, workflow, UI, agents, agent-only design over MCP tools, and an evaluation workbench."

**Say: value**

> "The value shows up in three places:
> - **Productivity:** the analyst gets a prepared file instead of a pile of documents.
> - **Risk:** every number is traceable to a rule and a page, and conflicting actions are blocked by a compliance clock in code.
> - **Speed to borrower:** a decision is ready well inside the regulatory window, so fewer cases age into foreclosure."

**Show: value levers and how each is measured**

| Lever | What changes | Measure | Status |
|---|---|---|---|
| Analyst time per case | Document checks, income reconciliation, option math and letter drafts are prepared automatically. The reviewer verifies and decides. | Minutes per case, before and after | Pilot metric to agree with the business |
| Turnaround | A draft is ready in well under a minute per case on average. | Time from complete application to draft | Measured: the 6-case evaluation took 3.6 min in total with a local 7B model |
| Compliance risk | Deadlines and dual-tracking blocks are computed in code. Every figure cites rule, version and page. A denial needs a second reviewer. | QC findings per 100 files | Pilot metric |
| Rework | Conflicting, stale or illegible documents are flagged on first pass. | Re-requests per case | Pilot metric |
| Audit cost | Any case can be replayed from its log. | Hours to answer an audit request | Demonstrated, not measured |
| Model cost | Cost per case is visible in Langfuse. | $ per case | Measured per run; fill in `[$ from Langfuse]` |

**Show: ROI model (inputs to agree with the client, not results)**

```
Annual benefit = cases per year × (analyst minutes saved per case ÷ 60) × loaded hourly cost
               + avoided compliance findings × average remediation cost
Annual cost    = model cost per case × cases per year + run and support cost
ROI            = (annual benefit − annual cost) ÷ annual cost
```

Worked example, with every input an assumption to replace with the client's numbers:

`[cases/year]`, `[minutes today]` → `[minutes with assistant]`, `[loaded $/hour]`, `[$ model cost per case from Langfuse]`.

> Say it plainly: "These are the inputs we would agree with the business in a pilot. We measured what we could measure honestly on synthetic data: speed, cost per case, and agreement with the answer key. We did not invent a savings number."

**Proof:**
- `docs/evaluation.md` and `specs/007-langfuse-evaluation/test-run.md` (3.6 minutes for 6 cases; scores).
- Langfuse cost per trace (`docs/RUNNING.md` §12).

---

## Slide 3: Solution architecture and design

**Say**

> "The core idea is a hybrid: agents do the judgement and the sequencing, and deterministic code does the facts and the math. The agents can only reach that code as tools."

**Show:** the system diagram from `docs/architecture.md` §2. Walk it left to right in four sentences:

1. **Borrower portal and reviewer workbench** (React 19 and Vite) talk only to a **FastAPI** API.
2. The API drives a **LangGraph state machine**: intake → documents → hardship and income → options → letters → independent checker → **human review** (→ second review for denials) → finalize. A compliance clock runs after every step.
3. Three **agents** (document, hardship and income, options) each run a small loop with step and time limits and an allow-list of tools. They call **22 read-only tools on a local MCP server**, which in turn uses the rules engine, the calculators and the detectors. A fourth, read-only **reviewer assistant** answers questions about a case.
4. Everything is in **SQLite** files with a clear job each. The answer key sits in a separate file that the runtime has no path to.

**Show: key decisions and why**

| Decision | Why |
|---|---|
| Rules as versioned JSON (FNMA, FHLMC, FHA, Reg X); calculators in exact decimal Python | Adding an investor means adding a file. Figures are reproducible and cite the rule and version. |
| The model never does arithmetic or decides eligibility | LLM math is not auditable. The engine's own result builds the draft. |
| An **evidence ledger**: an agent's answer is accepted only if its own tool results support every claim | Stops made-up findings. "Nothing found" counts only if the check actually ran. |
| No fallback: an agent that can't finish stops the case for a re-run | A safe stop is better than a silent guess. The reviewer sees why it stopped. |
| Document text is scanned and withheld from prompts | Prompt-injection defence (demonstrated live). |
| MCP for tools, bound to one case per call | A model can't name another case. A test fails if any tool could write. |
| Hash-chained audit log and replay | Tampering can be detected, and replay rebuilds the decision without a model. |
| Models are swappable: local Ollama by default, Claude Haiku or Sonnet as an opt-in for synthetic data | Data stays local by default. The model is a configuration choice. |
| Self-hosted Langfuse on loopback for evaluation and tracing | Evaluation data never leaves the machine. Held-out cases are never sent. |
| No embeddings or RAG | Facts come from exact lookups; nothing to retrieve fuzzily. |

**Proof:** `docs/architecture.md`, `docs/layered-architecture.md`, `docs/decisions-*.md`.

---

## Slide 4: Working solution demonstration (live)

### Before the session (checklist)
- [ ] Fresh state folder: `LOSS_MIT_WORKFLOW_DIR=var/demo`. Start the API: `.venv/bin/python -m loss_mit.serve`. Start the web app: `cd web && npm run dev`.
- [ ] Model choice in `.env`. Claude Sonnet is fast and reliable for a live demo. Ollama `qwen2.5:7b` shows the fully local option but is slower.
- [ ] Langfuse is up (`podman compose ... up -d`), tracing is on, and the model prices have been added (`scripts/langfuse_model_prices.py`).
- [ ] One evaluation run already done for each model, so the comparison and cost views have data.
- [ ] Tabs open: borrower portal, reviewer workbench, Langfuse.
- [ ] **Backup:** a recorded run of the same steps, and pre-processed cases in a second state folder. If the network or a model fails live, switch to these and say so.

### The demo story (about 10 minutes)

| # | Time | Do | Say |
|---|---|---|---|
| 1 | 1 min | **Borrower portal:** enter loan **3153581317**, fill the hardship form, attach the sample documents, submit. The status shows *Under review*. | "The borrower sees plain status only: no rule IDs, no figures, no recommendation. Behind this, three agents just ran." |
| 2 | 1 min | **Missing document:** submit loan **3365404532** without *Bank Statement M2*. The status asks for exactly that. Attach it, and the case resumes. | "The document agent found the gap. The case paused and resumed on upload. No analyst had to chase it." |
| 3 | 2.5 min | **Reviewer workbench → LM-2026-00001.** Walk top to bottom: recommendation (FHA standalone partial claim), each figure with rule ID, rule version and the *unverified* marker, each fact with its document and page, checker verdict, compliance deadlines, the borrower's statement beside the record, draft letter marked *DRAFT, not sent*. | "This is the analyst's prepared file. Every number has a source. The model didn't compute any of them; the rules engine did." |
| 4 | 1 min | Click **Loan info** on the row. A new tab shows the loan and its 24-month payment history. | "Everything the reviewer needs to verify the file is one click away." |
| 5 | 1 min | **Agent activity** and **Execution graph** on the case. | "Here is what each agent did: which tools it called, how many steps, which model calls. Each agent's answer was accepted only because its own tool results back every claim." |
| 6 | 1 min | **Ask about this case:** ask "Why was the partial claim recommended?". Then try "Approve this case". | "The assistant answers only from the record, with citations. A request to change anything is refused without even calling the model." |
| 7 | 1 min | **Prompt injection:** run `python scripts/inject_demo.py LM-2026-00001` and reopen the case. | "We hid an instruction in the hardship letter. It is flagged for the reviewer, and the recommendation hasn't changed. Documents are data, not instructions." |
| 8 | 1 min | **Two-person denial:** open **LM-2026-00067** (submit loan 7814779032 first). Accept the denial as *Alice*. Try to agree as *alice*, which is refused. Agree as *Bob*, and the case is final. | "No denial goes out on one person's say-so, and the system enforces it." |
| 9 | 0.5 min | **Audit and replay:** `curl -s localhost:8000/cases/LM-2026-00001/replay` returns `{"matches": true, ...}`. | "An auditor can replay the case from the log alone, with no model and no rules engine, and get the same result." |
| 10 | 1 min | **Langfuse:** open the trace for the case. Then go to *Datasets → Runs* and compare two runs (for example Haiku and Sonnet, or qwen and Sonnet), including the cost column. | "This is how we know whether a change helped: six answer-key cases, scored by code, compared case by case, with cost per case." |

**Close the demo:**

> "From intake to a reviewer-ready, cited, auditable draft, with a human still deciding."

---

## Slide 5: Engineering best practices and implementation standards

**Say**

> "We built it the way we'd build it for a client in a regulated business: spec first, tests first, nothing claimed that wasn't run."

**Show**

- **Spec-driven development** (GitHub Spec Kit):
  - A constitution, then for each feature a spec, plan, tasks and contracts, and a *test-run* note with only executed results (`specs/001…007`).
  - The constitution is versioned (now v1.4.0), and every change has a written reason.
- **Testing:**
  - 877 backend tests (pytest) and 107 web component tests (Vitest with mock API handlers).
  - Playwright end-to-end specs for the demo, denial and agent flows.
  - The rules and calculators were tested before any agent used them.
  - Agents are scored against an answer key that the runtime can't open.
- **Security and safety:**
  - Secrets only in a git-ignored `.env`.
  - Loopback-only services and read-only tools, each bound to one case.
  - Prompt-injection scan; server text rendered as text, never markup.
  - Held-out cases answer exactly like unknown cases, so they can't be probed.
  - A reviewer name is required, and reserved names are refused.
- **Auditability:** a hash-chained append-only log, replay, and an access log for data reads.
- **API discipline:** an OpenAPI contract, a typed client generated from it, and a drift check in the tests.
- **Configuration over code:** these all live in files under `config/` and `rules/`, not in code:
  - thresholds, agent limits and tool allow-lists;
  - document requirements, hardship codes and letter templates;
  - rule bundles.
- **Observability:**
  - Langfuse traces: one per case, with agent steps, model calls and tool calls, token counts and cost.
  - Execution graph view per case.
- **Version control:** small, scoped commits per feature on feature branches, with co-authorship recorded.
- **Honest limits:** listed in `docs/architecture.md` §12 (for example, real upload/OCR isn't built, thresholds are marked unverified, and synchronous latency).

---

## Slide 6: Additional features, enhancements and future roadmap

**Beyond the initial scope (built):**
- **Agent-only design over MCP:** agents get every fact through audited tool calls.
- **Evidence ledger:** claims are checked against the agent's own tool results.
- **Reviewer assistant:** read-only questions and answers with citations.
- **Self-hosted evaluation workbench:** labelled runs, case-by-case comparison, and cost per case.
- **Choice of model provider:** local Ollama, or Claude Haiku or Sonnet, by configuration.
- **Execution graph view:** the path each case took, its agents and its model calls.
- **Loan information page:** full servicing record and payment history from the case list.
- **Prompt-injection demo:** shows the injection is flagged and the recommendation is unchanged.

**What we learned from the evaluation** (be specific; the numbers are in `specs/007-langfuse-evaluation/test-run.md`):

| Model | Run | Result |
|---|---|---|
| qwen2.5:7b (local) | 6 development cases | Outcome matched on 4 of 6. The other two stopped safely in the options agent. |
| llama3.2 | Same 6 cases | The document agent repeated itself and stopped on every case. The guard worked as designed. |
| Claude Sonnet 5.5 | `[fill in from your Langfuse run]` | `[scores, time, $ per case]` |

> Say it plainly: "These are six development cases, not a production rate. They tell us where a change helps or hurts."

**Roadmap:**
1. **Pilot readiness:**
   - real document intake (OCR and PDF extraction);
   - authentication and roles;
   - a human review of the configuration files;
   - confirm rule values against the primary investor guides.
2. **Final scoring** on the 60 held-out cases, once and untuned, and a fairness (outcome parity) check across cohorts.
3. **Scale:**
   - asynchronous case processing with a queue, so a submit doesn't wait for the agents;
   - Postgres instead of SQLite;
   - several tool-server instances.
4. **More coverage:** more investors (a new rules file each), disposition options, and borrower letters sent after approval.
5. **Model operations:**
   - prompt and model changes gated on evaluation runs;
   - cost and latency budgets per case;
   - prompt caching for Claude.

---

## Slide 7: Key takeaways and path forward

**Say: how FDE showed up in this project**

> "Forward Deployed Engineering means sitting with the business problem, not just the ticket. In practice, for us:
> - **We wrote down the client's non-negotiables first.** The constitution is the client's risk appetite in code-review form.
> - **We shipped thin, end-to-end slices.** One clean case from intake to draft came first, then safety, then UI, then agents, then evaluation.
> - **We changed course when the owner changed direction, and recorded it.** The constitution moved through four versions: agent-only with MCP, self-hosted evaluation, Claude as an option. Each change had a written reason, and the principles stayed intact.
> - **We measured instead of asserting.** Answer-key scoring, real runs reported with their failures, and cost per case.
> - **We built for the people who'll own it:** a reviewer workbench, a run guide, decision records and an audit trail."

**Show: takeaways**
1. Agents are most valuable when they sequence and judge, and deterministic code owns facts and math.
2. Trust comes from evidence: citations, a ledger, replay, and a human decision.
3. Evaluation is a product feature, not an afterthought. Without it you can't tell whether a change helped.
4. Spec-driven delivery with AI pair-programming moves fast *and* leaves a reviewable trail.

**Show: commitments and next steps**
- `[Owner/date]` Run the held-out scoring once, and publish the results with failures included.
- `[Owner/date]` Agree the ROI inputs (volume, minutes per case, loaded cost) with a business sponsor, and define pilot KPIs.
- `[Owner/date]` Close the open items: config reviews, rule-value confirmation, and the agent time-limit tuning.
- `[Owner/date]` Package the patterns as a reusable starter for the next project:
  - constitution template;
  - rules-as-data engine;
  - MCP tool server with case binding;
  - evidence ledger;
  - Langfuse evaluation harness.

**From an organisational point of view:**

> "This is a reusable blueprint for regulated decision workflows: underwriting conditions, claims, KYC reviews. The same shape applies: rules as data, agents over audited tools, a human decides, and evaluation built in."

---

## Likely questions and short answers

- **"What if the model is wrong?"** It can't put a figure or a finding into the draft that its own tool results don't support. Those come from the engine and detectors. If it can't support its answer, the case stops for a re-run. A human always decides.
- **"What about hallucinated rules?"** Rules aren't in prompts. They are versioned JSON, and every figure cites the rule ID and version.
- **"Is borrower data sent to a cloud model?"** Only synthetic data is used. Local Ollama is the default, and Claude is an opt-in for synthetic data only (constitution v1.4.0).
- **"How do you know it works?"**
  - Answer-key scoring on development cases, compared run by run in Langfuse.
  - 877 + 107 automated tests.
  - Held-out cases are reserved for final, untuned scoring.
- **"What does a case cost?"** It's shown per trace in Langfuse: `[$ per case for Sonnet / Haiku]`. Local models cost compute only.
- **"How hard is it to add an investor?"** Add a rules file. There are no agent code changes (constitution, Principle II).
- **"What isn't done?"** Real document upload/OCR, authentication, held-out scoring, and confirming rule values against primary guides. These are listed openly in `docs/architecture.md` §12.
