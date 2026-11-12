import { useState } from "react";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import { reviewerName } from "./format";

type Answer = { question: string; answerable: boolean; answer: string; verified: boolean; citations: { kind: string; ref: string }[] };

/** Ask a question about this case. The answer comes from the stored record only. This panel has no control that changes the case. */
export function Assistant({ caseId }: { caseId: string }) {
  const [name, setName] = useState(reviewerName.get());
  const [question, setQuestion] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useState<Answer[]>([]);

  async function ask() {
    const problems: string[] = [];
    if (!name.trim()) problems.push("Enter your name.");
    if (!question.trim()) problems.push("Type a question.");
    if (question.trim().length > 500) problems.push("Keep the question under 500 characters.");
    if (problems.length) { setError(problems.join(" ")); return; }
    setBusy(true); setError(null);
    try {
      const r = await call(api.POST("/cases/{case_id}/ask", { params: { path: { case_id: caseId } }, body: { reviewer: name.trim(), question: question.trim() } }));
      reviewerName.set(name.trim());
      setAnswers((a) => [{ question: question.trim(), answerable: r.answerable, answer: r.answer, verified: r.verified, citations: r.citations }, ...a]);
      setQuestion("");
    } catch (e) {
      setError((e as ApiError).message);
    } finally { setBusy(false); }
  }

  return (
    <section aria-labelledby="ask-h">
      <h2 id="ask-h">Ask about this case</h2>
      <p>Answers come from the case record only. Sources and numbers are checked against it; the wording is the model's, so read the record for anything that matters. The assistant cannot approve, change or send anything; use the decision controls for that.</p>
      {error && <div role="alert" className="field-error">{error}</div>}
      <label htmlFor="ask-name">Your name (for the question log)</label>
      <input id="ask-name" value={name} onChange={(e) => setName(e.target.value)} />
      <label htmlFor="ask-q">Question</label>
      <textarea id="ask-q" rows={2} maxLength={600} value={question} onChange={(e) => setQuestion(e.target.value)} />
      <p><button type="button" disabled={busy} onClick={() => void ask()}>{busy ? "Asking…" : "Ask"}</button></p>
      {answers.map((a, i) => (
        <div className="panel" key={answers.length - i}>
          <div><strong>You asked:</strong> {a.question}</div>
          <div><strong>{a.verified ? "Answer (checked against the record):" : "Answer (not verified):"}</strong> {a.answer}</div>
          {a.citations.length > 0 && <div>Sources: {a.citations.map((c) => `${c.kind.toLowerCase()} ${c.ref}`).join(", ")}</div>}
        </div>
      ))}
    </section>
  );
}
