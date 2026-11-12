# Conversation flow

Who says what to whom, in order. "Conversation" here means three exchanges:

1. **The case journey:** the borrower, the system and the reviewer (sections 1–4).
2. **An agent's conversation with its model:** the message exchange inside one agent run (section 5).
3. **The reviewer's conversation with the assistant:** one question and one answer (section 6).

Each section says which steps are plain code, which are a model and which are a person. Source files are named so the steps can be checked.

## Key to the diagrams

| Label | Meaning |
|---|---|
| Code | Plain Python, deterministic |
| Model | An Ollama model call (qwen2.5:7b, or llama3.2 for the letter checker) |
| Human | A borrower or reviewer acting in the browser |

## 1. Overview: one case from request to decision

```mermaid
sequenceDiagram
  actor B as Borrower
  participant UI as Web app
  participant API as FastAPI
  participant S as Case service
  participant G as Graph (nodes + agents)
  actor R as Reviewer

  B->>UI: Enter loan number
  UI->>API: POST /borrower/lookup
  B->>UI: Fill hardship form, attach sample documents, submit
  UI->>API: POST /borrower/cases (statement + attach list)
  API->>S: submit(seed_from_store=False)
  S->>G: run: intake, documents, ...
  alt a required document is missing
    G-->>S: paused (NEEDS_MORE) with a request for the missing item
    S-->>UI: status + request
    B->>UI: Attach the missing document
    UI->>API: POST /borrower/cases/{ref}/documents
    API->>S: upload, resume
    S->>G: documents runs again
  end
  G->>G: hardship_income, options, letters, checker
  G-->>S: paused at review (AWAITING_REVIEW)
  R->>UI: Open the case from the list
  UI->>API: GET /cases/{id}
  R->>UI: Approve, change option or reject (with name)
  UI->>API: POST /cases/{id}/decision
  alt denial or rejection
    G-->>S: paused (AWAITING_SECOND_REVIEW)
    R->>UI: A different reviewer decides
  end
  G->>G: finalize (records the decision, sends nothing)
  UI->>API: GET /borrower/cases/{ref}?loan_number=...
  API-->>B: status as the borrower sees it
```

Two properties hold at every step: the browser talks only to the API, and no edge in the graph is chosen by a model or by document text (`graph/routing.py` reads typed state only).

## 2. Borrower side, step by step

| # | Borrower does | System does | Kind |
|---|---|---|---|
| 1 | Enters a loan number | `POST /borrower/lookup` checks the loan exists and returns what the form needs (for example which documents are required) | Code |
| 2 | Fills the hardship form: loan number, hardship reason and start date, income and expenses, intent to keep the home | Field checks run in the API (digits only, non-negative amounts) and errors name the field | Code |
| 3 | Chooses "Attach sample document" for each required type, then submits | `POST /borrower/cases` creates the case with the borrower's statement and the prepared documents. The case is built from what was typed, not pre-filled from the store (`seed_from_store=False`) | Code |
| 4 | Sees the status page | `GET /borrower/cases/{ref}?loan_number=...` returns a borrower-safe view: status, and any request for missing items | Code |
| 5 | If asked for a document: attaches it | `POST /borrower/cases/{ref}/documents`. Only a type the case still needs is accepted (422 otherwise); 409 `WRONG_STATE` if the case is not waiting. The upload replaces any earlier document of that type and the case resumes | Code |

What the borrower never sees: findings, rule ids, the checker's flags, agent activity, or the draft letters before a reviewer acts.

## 3. Inside the graph: what happens after submit

```mermaid
flowchart TD
  I[intake - Code] --> D[documents - Code, then Document agent]
  D -->|blocking item missing and pause allowed| W[await_documents - pause]
  W -->|upload| D
  D -->|otherwise| H[hardship_income - Code, then agent]
  H --> O[options - Code, then agent]
  O --> L[letters - Code]
  L --> C[checker - Code checks, Model advisory]
  C --> RV[review - Human]
  RV -->|ACCEPT or CHANGE_OPTION, no second review| F[finalize - Code]
  RV -->|requires second review| S2[second_review - Human]
  S2 -->|ACCEPT| F
  S2 -->|anything else| RV
  RV -->|no valid decision yet| RV
```

A `clock` step (Code) runs after every node and updates the compliance deadlines.

| Node | Conversation with a model | What the model can and cannot do |
|---|---|---|
| `documents` | Document agent (section 5) and an optional instruction check on text fields | Proposes findings; the standard checks confirm, add or discard. Cannot clear a flag |
| `hardship_income` | Hardship agent; a single classification call only if the coded reason has no class | Cannot write an income figure; status comes from code |
| `options` | Options agent explains the rules engine result | Cannot choose the recommendation or compute a figure |
| `letters` | None | Templates are filled with computed figures |
| `checker` | One call to llama3.2 asks whether the letters agree with the outcome | Advisory only; the verdict comes from four deterministic checks |
| `review`, `second_review` | None | The graph stops here until a person acts |

## 4. Reviewer side, step by step

| # | Reviewer does | System does | Kind |
|---|---|---|---|
| 1 | Opens the case list | Lists cases (held-out cases are not listed or readable) | Code |
| 2 | Opens a case | `GET /cases/{id}` returns the recommendation, rule ids and versions, documents, findings (checker and instruction flags), statement versus record, deadlines, draft letters, agent activity and history | Code |
| 3 | Acknowledges findings that require it | `POST /cases/{id}/actions` records who acknowledged what | Code |
| 4 | Optionally asks the assistant a question | Section 6 | Model |
| 5 | Decides: accept, change option, or reject. A reviewer name is required, and reserved names (system, agent, checker and others) are refused | `POST /cases/{id}/decision`. Edge: `route_decision` | Human, then Code |
| 6 | For a denial or rejection, a **different** reviewer decides again | `second_review` is entered; the same name is refused. A second ACCEPT goes to `finalize`; any other answer returns the case to `review` for another round | Human, then Code |
| 7 | (nothing) | `finalize` records the decision. No letter is sent | Code |

Finalize is reached only from `route_decision` or `route_second`. If finalize does not succeed (`final_ok` false), the case goes back to `review`.

## 5. An agent's conversation with its model

All four agents run the same loop (`graph/agents/loop.py`). The messages below are the real roles used.

```mermaid
sequenceDiagram
  participant L as Agent loop (Code)
  participant M as Model
  participant T as Tools (Code)

  L->>M: system: "You are the {name} agent ... call submit_answer ..."
  L->>M: user: goal + context
  Note over L,M: the model is also given the tool list and a submit_answer tool
  loop until answer, a limit, a repeat or a failure
    M-->>L: tool call (or no tool call)
    alt no tool call
      L->>M: user: "Call a tool, or call submit_answer to finish."
    else tool not on the agent's allow-list
      L->>L: refusal logged, step recorded
    else same call as the one before
      L->>L: stop (STOPPED_REPEAT)
    else allowed tool
      L->>T: call
      T-->>L: result (JSON)
      L->>M: tool: result
    end
  end
  M-->>L: submit_answer(JSON)
  alt answer fits the schema
    L->>L: accept (COMPLETED)
  else it does not fit
    L->>M: tool: error "your answer was not in the required shape; try again"
    Note over L,M: a second invalid answer stops the run (FELL_BACK_INVALID)
  end
```

After the loop ends, the node reconciles the agent's answer with the standard result (Code). The record of the run (steps, outcome, what was confirmed, added or discarded) is stored and shown to the reviewer as agent activity.

**Ways a run can end:**

| Outcome | Meaning | What the case does |
|---|---|---|
| `COMPLETED` | A valid answer was submitted | Answer is reconciled with the standard path |
| `STOPPED_STEPS` | Step limit reached | Standard path supplies the result |
| `STOPPED_TIME` | Time limit reached (checked between steps) | Standard path supplies the result |
| `STOPPED_REPEAT` | Same call twice in a row | Standard path supplies the result |
| `FELL_BACK_INVALID` | Two invalid answers | Standard path supplies the result |
| `FELL_BACK_UNAVAILABLE` | The model failed or is unreachable | Standard path supplies the result |

In every non-completed outcome the case continues, without delay and with the same draft it would have had with agents off.

**What is in the conversation, and what is kept out:**

- Every tool result is JSON built by the system. Borrower-written text appears only where a tool is labelled untrusted, and the Document agent and the assistant never receive it.
- The model's answer has no free-text field where an attacker's words could be carried through (the exceptions are covered in `docs/agents-and-prompts.md`, Part C).
- Each model call and step is written to the audit log. A replay serves the model's replies from that log, so it makes no new calls.

## 6. The reviewer's conversation with the assistant

```mermaid
sequenceDiagram
  actor R as Reviewer
  participant UI as Ask panel
  participant API as POST /cases/{id}/ask
  participant A as Assistant (Code + Model)

  R->>UI: Enter name and question, press Ask
  UI->>API: question (1 to 500 characters)
  API->>A: ask()
  A->>A: 404 if the case is unknown or held out; 422 if the name is unusable
  alt agents off or no model
    A-->>UI: 503 AGENTS_UNAVAILABLE
  else the question asks for a change (approve, send, edit, and so on)
    A-->>UI: fixed refusal, model not called
  else a question about the record
    A->>A: take a snapshot of the record
    A->>A: run the agent loop with 7 read-only tools
    A->>A: verify(answer, record)
    alt not answerable
      A-->>UI: "The case record does not contain the answer."
    else citations, numbers and decision words all check out
      A-->>UI: answer + sources, shown as checked against the record
    else any check fails
      A-->>UI: "I could not verify that answer from the record." (marked not verified)
    end
  end
  A->>A: store the exchange and audit it
```

Notes:

- The assistant has no tool that writes. The only things written are the exchange itself and audit entries.
- The panel has one button, Ask. It cannot change the case.
- The panel keeps the question when a system error is shown, so the reviewer can retry.
- Each exchange is logged under its own step number (10000 and up), so it never collides with a graph step.

## 7. Where each kind of step happens

| Kind | Steps |
|---|---|
| **Code** | Lookup, form validation, case creation, completeness, staleness, legibility, conflict detection, pattern scan, hardship mapping, income reconciliation, eligibility rules, term calculations, letters from templates, deterministic checker checks, deadlines, routing, finalize, audit |
| **Model** | The four agents' reasoning, instruction check, hardship classification (fallback), advisory letter check, assistant answer. Always proposals, always checked or labelled advisory |
| **Human** | The borrower's submission and uploads, the reviewer's acknowledgements and decision, and a different reviewer's second decision for denials |

## 8. Limits of this description

- The borrower "upload" attaches a prepared synthetic document. No file is received, and nothing is extracted from a PDF or image.
- The flow reflects the code as read this session. I did not run it again to produce this document.
- Latency is synchronous: a submit waits for the agents to finish, up to their configured time limits (10 steps and 60 seconds for the Document agent, for example).
