import { useState } from "react";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import type { CaseDetail } from "../api/types";
import { words } from "./format";

/** The reason an agent stopped, in plain words. The values are the system's fixed codes; unknown codes are shown as they are. */
export const STOP_TEXT: Record<string, string> = {
  MODEL_UNAVAILABLE: "the model could not be reached",
  INVALID_ANSWER: "the agent's answer was not in the required form",
  UNSUPPORTED_CLAIM: "the agent's answer claimed something its own tool results do not support",
  STEP_LIMIT: "the agent reached its step limit",
  TIME_LIMIT: "the agent reached its time limit",
  REPEAT: "the agent repeated the same call",
  TOOLS_UNAVAILABLE: "the tool server could not be reached",
};

/** Shown instead of the decision panel when an agent could not finish. Nothing was filled in for that step; a reviewer re-runs it. */
export function StoppedBanner({ c, reload }: { c: CaseDetail; reload: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const stop = c.stopped;
  if (!stop) return null;

  async function rerun() {
    setBusy(true);
    try { await call(api.POST("/cases/{case_id}/rerun", { params: { path: { case_id: c.case_id } } })); setError(null); await reload(); }
    catch (e) { setError((e as ApiError).message); } finally { setBusy(false); }
  }

  return (
    <section aria-labelledby="stop-h" className="panel">
      <h2 id="stop-h">An agent stopped</h2>
      {error && <div role="alert" className="field-error">{error}</div>}
      <p>
        The <strong>{words(stop.agent)}</strong> agent could not finish: {STOP_TEXT[stop.reason] ?? stop.reason}.
        Nothing was filled in for this step, and no decision can be recorded until it has run.
      </p>
      <button className="primary" type="button" disabled={busy} onClick={() => void rerun()}>Re-run this step</button>
    </section>
  );
}
