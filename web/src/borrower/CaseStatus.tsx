import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import type { BorrowerView } from "../api/types";
import { recall, remember } from "./memory";

const POLL_MS = 5000;
const DONE = ["DECISION_MADE", "NEEDS_ATTENTION"];
const BADGE: Record<string, string> = { RECEIVED: "info", NEEDS_MORE: "warn", UNDER_REVIEW: "info", DECISION_MADE: "ok", NEEDS_ATTENTION: "bad" };
export const CASE_NOT_FOUND = "We could not find that case. Check the case reference and loan number.";

export function CaseStatus() {
  const { ref = "" } = useParams();
  const [loan, setLoan] = useState<string | null>(() => recall("loan"));
  const [typed, setTyped] = useState("");
  const [view, setView] = useState<BorrowerView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(async () => {
    if (!loan) return;
    try {
      const v = await call(api.GET("/borrower/cases/{case_ref}", { params: { path: { case_ref: ref }, query: { loan_number: loan } } }));
      setView(v); setError(null);
    } catch (e) {
      const a = e as ApiError;
      setError(a.code === "CASE_NOT_FOUND" ? CASE_NOT_FOUND : a.message);   // the last good view stays on screen
    }
  }, [loan, ref]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!loan || (view && DONE.includes(view.status))) return;
    timer.current = setInterval(() => { void load(); }, POLL_MS);
    return () => { if (timer.current) clearInterval(timer.current); };
  }, [loan, view, load]);

  async function attach(documentType: string) {
    if (!loan) return;
    setBusy(documentType);
    try {
      setView(await call(api.POST("/borrower/cases/{case_ref}/documents", { params: { path: { case_ref: ref } },
        body: { loan_number: loan, document_type: documentType } })));
      setError(null);
    } catch (e) { await load(); setError((e as ApiError).message); } finally { setBusy(null); }   // refresh first, then show why
  }

  if (!loan) {
    return (
      <>
        <h1>Your case</h1>
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); if (/^\d+$/.test(typed.trim())) { remember("loan", typed.trim()); setLoan(typed.trim()); } }}>
          <label htmlFor="loan">Enter your loan number to see case {ref}</label>
          <input id="loan" inputMode="numeric" value={typed} onChange={(e) => setTyped(e.target.value)} />
          <p><button className="primary" type="submit">View status</button></p>
        </form>
      </>
    );
  }
  return (
    <>
      <h1>Your case</h1>
      <p>Case reference: <strong>{ref}</strong> (keep this to come back)</p>
      {error && <div role="alert" className="field-error">{error}</div>}
      {view && (
        <section aria-live="polite">
          <p><span className={`badge ${BADGE[view.status] ?? "info"}`}>{view.headline}</span></p>
          <p>{view.message}</p>
          {view.requests.length > 0 && (
            <>
              <h2>What we still need</h2>
              <ul>
                {view.requests.map((r) => (
                  <li key={r.document_type + r.reason} className="attach-row">
                    <span className="name">{r.text}</span>
                    {view.uploadable.some((u) => u.document_type === r.document_type) && (
                      <button type="button" disabled={busy === r.document_type} onClick={() => attach(r.document_type)}
                        aria-label={`Attach sample document for ${r.label}`}>Attach sample document</button>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
          {!view.can_upload && !DONE.includes(view.status) && view.status !== "NEEDS_MORE" && <p>This case is closed to changes while we review it.</p>}
          {view.status === "DECISION_MADE" && <p>This case is closed to changes.</p>}
        </section>
      )}
      <p><button type="button" onClick={() => void load()}>Refresh</button></p>
    </>
  );
}
