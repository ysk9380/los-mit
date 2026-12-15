import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import type { CaseListEntry } from "../api/types";
import { STATUS_BADGE, ageOf, reviewerName, words } from "./format";
import { STOP_TEXT } from "./StoppedBanner";

const POLL_MS = 5000;

export function CaseList() {
  const [cases, setCases] = useState<CaseListEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState(reviewerName.get());

  const load = useCallback(async () => {
    try { setCases((await call(api.GET("/cases", {}))).cases); setError(null); }
    catch (e) { setError((e as ApiError).message); }   // the last good list stays on screen
  }, []);
  useEffect(() => { void load(); const t = setInterval(() => { void load(); }, POLL_MS); return () => clearInterval(t); }, [load]);

  return (
    <>
      <h1>Cases</h1>
      <label htmlFor="who">Your name (typed, not authenticated)</label>
      <input id="who" value={name} onChange={(e) => { setName(e.target.value); reviewerName.set(e.target.value); }} />
      {error && <div role="alert" className="field-error">{error}</div>}
      <p><button type="button" onClick={() => void load()}>Refresh</button></p>
      {cases && cases.length === 0 && <p>There are no cases yet.</p>}
      {cases && cases.length > 0 && (
        <div className="scroll-x">
          <table>
            <thead><tr><th>Case</th><th>Status</th><th>Outcome</th><th>Age</th><th>Needs</th><th>Open flags</th></tr></thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.case_id}>
                  <td><Link to={`/reviewer/case/${c.case_id}`}>{c.case_id}</Link>
                    <div><a href={`/reviewer/loan/${encodeURIComponent(c.case_id)}`} target="_blank" rel="noopener noreferrer"
                      aria-label={`Loan information for ${c.case_id} (opens in a new tab)`}>Loan info</a></div></td>
                  <td><span className={`badge ${STATUS_BADGE[c.status] ?? "info"}`}>{c.status === "AGENT_STOPPED" ? "Agent stopped" : words(c.status)}</span>{c.stop_reason && <div>{STOP_TEXT[c.stop_reason] ?? c.stop_reason}</div>}</td>
                  <td>{c.final_outcome ? words(c.final_outcome.replace("OPTION:", "")) : words(c.outcome)}</td>
                  <td>{ageOf(c.created_at)}</td>
                  <td>{c.waits_on_person ? <strong>Waits on you{c.stage_needed ? ` (${c.stage_needed.toLowerCase()} review)` : " (re-run)"}</strong> : ""}</td>
                  <td>{c.open_flags}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
