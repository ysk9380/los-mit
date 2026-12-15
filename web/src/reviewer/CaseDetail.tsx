import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import type { CaseDetail as Detail } from "../api/types";
import { AgentActivity } from "./AgentActivity";
import { Assistant } from "./Assistant";
import { CheckerReport } from "./CheckerReport";
import { Citations } from "./Citations";
import { Deadlines } from "./Deadlines";
import { DecisionPanel } from "./DecisionPanel";
import { Flags } from "./Flags";
import { History } from "./History";
import { Letters } from "./Letters";
import { Recommendation } from "./Recommendation";
import { StatementVsRecord } from "./StatementVsRecord";
import { StoppedBanner } from "./StoppedBanner";
import { STATUS_BADGE, words } from "./format";

export const CASE_NOT_FOUND = "We could not find that case.";

export function CaseDetail() {
  const { id = "" } = useParams();
  const [c, setC] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setC(await call(api.GET("/cases/{case_id}", { params: { path: { case_id: id } } })));
      setError(null);
    } catch (e) {
      const a = e as ApiError;
      setError(a.code === "CASE_NOT_FOUND" ? CASE_NOT_FOUND : a.message);
    }
  }, [id]);
  useEffect(() => { void load(); }, [load]);

  return (
    <>
      <p><Link to="/reviewer">All cases</Link></p>
      <h1>Case {id}</h1>
      <p><a href={`/api/cases/${encodeURIComponent(id)}/execution`} target="_blank" rel="noopener noreferrer">
        Execution graph</a> <span className="muted">(opens in a new tab: the path this case took, its agents and model calls)</span></p>
      {error && <div role="alert" className="field-error">{error}</div>}
      {c && (
        <>
          <p><span className={`badge ${STATUS_BADGE[c.status] ?? "info"}`}>{words(c.status)}</span>
            {c.final_outcome && <> Final outcome: <strong>{words(c.final_outcome.replace("OPTION:", ""))}</strong></>}</p>
          <StoppedBanner c={c} reload={load} />
          <Flags findings={c.findings} />
          <Recommendation draft={c.draft} />
          <Citations draft={c.draft} />
          <CheckerReport checker={c.checker} />
          <AgentActivity runs={c.agent_runs} />
          <Deadlines deadlines={c.deadlines} />
          <Letters letters={c.letters} />
          <StatementVsRecord rows={c.statement_vs_record} />
          <History reviews={c.reviews} />
          <Assistant caseId={c.case_id} />
          {!c.stopped && <DecisionPanel c={c} reload={load} />}
          <p><button type="button" onClick={() => void load()}>Refresh</button></p>
        </>
      )}
    </>
  );
}
