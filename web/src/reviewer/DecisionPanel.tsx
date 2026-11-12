import { useRef, useState } from "react";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import type { CaseDetail } from "../api/types";
import { reviewerName, words } from "./format";

type Choice = "ACCEPT" | "CHANGE_OPTION" | "REJECT";

/** The human decision. The stage comes from the status the system reports; this panel never works out who must review. */
export function DecisionPanel({ c, reload }: { c: CaseDetail; reload: () => Promise<void> }) {
  const [name, setName] = useState(reviewerName.get());
  const [reason, setReason] = useState("");
  const [ticked, setTicked] = useState<string[]>([]);
  const [option, setOption] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [offerRerun, setOfferRerun] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const result = useRef<HTMLDivElement>(null);

  const draft = c.draft;
  const detail = (draft?.detail ?? {}) as { eligible_options?: string[] };
  const eligible = detail.eligible_options ?? [];
  const openFlags = c.findings.filter((f) => f.requires_ack && !f.acknowledged_by);
  const stage = c.status === "AWAITING_REVIEW" ? "FIRST" : c.status === "AWAITING_SECOND_REVIEW" ? "SECOND" : null;
  const stale = c.status === "NEEDS_RERUN" || draft?.status === "STALE" || offerRerun;

  const summary = done && <div ref={result} role="status" tabIndex={-1}>{done}</div>;
  if (c.status === "FINAL") return <section aria-labelledby="dec-h"><h2 id="dec-h">Decision</h2>{summary}<p>This case is final. No further decisions can be recorded.</p></section>;
  if (!stage && !stale) return <section aria-labelledby="dec-h"><h2 id="dec-h">Decision</h2><p>This case is not waiting for a reviewer (status: {words(c.status)}).</p></section>;

  async function rerun() {
    setBusy(true);
    try { await call(api.POST("/cases/{case_id}/rerun", { params: { path: { case_id: c.case_id } } })); setOfferRerun(false); setError(null); await reload(); }
    catch (e) { setError((e as ApiError).message); } finally { setBusy(false); }
  }

  if (stale) {
    return (
      <section aria-labelledby="dec-h">
        <h2 id="dec-h">Decision</h2>
        {error && <div role="alert" className="field-error">{error}</div>}
        <p>This draft is out of date: something changed after it was built. Re-run the case to get a current draft before deciding.</p>
        <button className="primary" type="button" disabled={busy} onClick={() => void rerun()}>Re-run the case</button>
      </section>
    );
  }

  const first = c.reviews.filter((r) => r.stage === "FIRST" && r.round === c.round).at(-1);

  async function send(decision: Choice) {
    const problems: string[] = [];
    if (!name.trim()) problems.push("Enter your name.");
    if (!reason.trim()) problems.push("Enter a reason.");
    const missing = openFlags.filter((f) => !ticked.includes(f.id)).map((f) => f.id);
    if (missing.length) problems.push(`Acknowledge every open flag: ${missing.join(", ")}.`);
    if (decision === "CHANGE_OPTION" && !option) problems.push("Choose the option to change to.");
    if (problems.length) { setError(problems.join(" ")); return; }
    setBusy(true); setError(null);
    try {
      await call(api.POST("/cases/{case_id}/decision", { params: { path: { case_id: c.case_id } }, body: {
        reviewer: name.trim(), stage: stage!, decision, chosen_option: decision === "CHANGE_OPTION" ? option : null,
        reason: reason.trim(), acknowledged_finding_ids: ticked } }));
      reviewerName.set(name.trim());
      setDone(`Recorded: ${words(decision)} by ${name.trim()}. Reason: ${reason.trim()}`);
      setReason(""); setTicked([]);
      await reload();
      setTimeout(() => result.current?.focus(), 0);
    } catch (e) {
      const a = e as ApiError;
      setError(a.message);                       // the system's own words, unchanged
      if (a.code === "DRAFT_STALE") setOfferRerun(true);
    } finally { setBusy(false); }
  }

  const outcome = draft?.outcome;
  return (
    <section aria-labelledby="dec-h">
      <h2 id="dec-h">{stage === "SECOND" ? "Second review" : "Decision"}</h2>
      {summary}
      <p>Reviewer names are not authenticated: type your own name. Nothing is final without a named reviewer.</p>
      {stage === "SECOND" && first && (
        <div className="panel">
          <strong>First reviewer:</strong> {first.reviewer} chose <strong>{words(first.decision)}</strong>. Reason: {first.reason}
          <div>A denial is only final when a different person agrees.</div>
        </div>
      )}
      {error && <div role="alert" className="field-error">{error}</div>}
      <label htmlFor="rname">Your name</label>
      <input id="rname" value={name} onChange={(e) => setName(e.target.value)} />
      <label htmlFor="rreason">Reason</label>
      <textarea id="rreason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
      {openFlags.length > 0 && (
        <fieldset>
          <legend>Acknowledge each open flag</legend>
          {openFlags.map((f) => (
            <label key={f.id}><input type="checkbox" checked={ticked.includes(f.id)}
              onChange={() => setTicked(ticked.includes(f.id) ? ticked.filter((x) => x !== f.id) : [...ticked, f.id])} />
              {" "}I have read flag {f.id}: {words(f.kind)}</label>
          ))}
        </fieldset>
      )}
      {stage === "FIRST" && outcome === "RECOMMENDED" && eligible.length > 0 && (
        <>
          <label htmlFor="ropt">Edit: choose a different eligible option</label>
          <select id="ropt" value={option} onChange={(e) => setOption(e.target.value)}>
            <option value="">Choose an option</option>
            {eligible.map((o) => <option key={o} value={o}>{words(o)}</option>)}
          </select>
        </>
      )}
      <p>
        {stage === "FIRST" && outcome === "RECOMMENDED" && <>
          <button className="primary" type="button" disabled={busy} onClick={() => void send("ACCEPT")}>Approve</button>{" "}
          <button type="button" disabled={busy} onClick={() => void send("CHANGE_OPTION")}>Edit: change to the chosen option</button>{" "}
        </>}
        {stage === "FIRST" && outcome === "NO_RETENTION_OPTION" && (
          <button className="primary" type="button" disabled={busy} onClick={() => void send("ACCEPT")}>Accept the denial recommendation</button>
        )}{" "}
        {stage === "FIRST" && (outcome === "CANNOT_DECIDE" || outcome === "OUT_OF_SCOPE") && (
          <button type="button" disabled={busy} onClick={() => void send("ACCEPT")}>Record referral (no decision)</button>
        )}{" "}
        {stage === "FIRST" && <button type="button" disabled={busy} onClick={() => void send("REJECT")}>Reject the request</button>}
        {stage === "SECOND" && <>
          <button className="primary" type="button" disabled={busy} onClick={() => void send("ACCEPT")}>Agree with the first reviewer</button>{" "}
          <button type="button" disabled={busy} onClick={() => void send("REJECT")}>Disagree</button>
        </>}
      </p>
    </section>
  );
}
