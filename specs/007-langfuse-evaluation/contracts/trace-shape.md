# Contract: Trace Shape

One trace per case run. Trace id = `create_trace_id(seed="<case_id>#<run_no>")`.

```text
trace  name=case  session=<case_id>  metadata={case_id, run_no, label?}
├─ span  name=<node>  (intake, documents, hardship_income, options, letters, checker, review, agent_stopped, ...)
│   ├─ agent  name=<AGENT>  (DOCUMENT, HARDSHIP_INCOME, OPTIONS; inside their nodes only)
│   │   ├─ span  name=step <n>
│   │   │   ├─ generation  name=<model call>  model=<model name>  input/output masked
│   │   │   └─ tool  name=<MCP tool>  input={tool args}  output=<masked result>
│   │   └─ ... until submit_answer, a stop, or the end of the node
│   ├─ tool  name=<plain-code tool>  (non-agent steps, e.g. the clock)
│   └─ generation  name=checker  (letters checker, advisory)
└─ ...
```

**Always**:
- Every generation and tool span corresponds to one audit entry (`LLM_CALL` / `TOOL_CALL`) with the same `call_key`, stored as `metadata.call_key`.
- Each span has its start and end time. A failed call has `level=ERROR` and the error text.
- An agent stop is recorded as an event on the agent span with the stop reason.

**Only where a model saw it**:
- The borrower's hardship-letter text. The hardship agent reads it on purpose through `read_hardship_letter`, labelled untrusted, so it appears in that tool's output and in the hardship agent's model inputs, and nowhere else. This follows FR-004, which withholds from traces exactly what is withheld from models. Checked by `tests/integration/test_tracing.py` (b).

**Never**:
- Any key that starts with `_`, at any depth (untrusted borrower text, conflicting values, bulky engine output).
- Strings longer than 2,000 characters or lists longer than 200 items (cut, with a marker).
- Spans from replay mode.
- Anything from a run in evaluation mode, which is the only mode in which held-out cases run.
- The Langfuse keys or any `.env` value.
