import type { CaseDetail } from "../api/types";
import { words } from "./format";

type Run = CaseDetail["agent_runs"][number];

const OUTCOME_TEXT: Record<string, string> = {
  STOPPED_STEPS: "The agent was stopped at its step limit. The standard checks supplied the result.",
  STOPPED_TIME: "The agent was stopped at its time limit. The standard checks supplied the result.",
  STOPPED_REPEAT: "The agent was stopped because it repeated a call. The standard checks supplied the result.",
  FELL_BACK_UNAVAILABLE: "The model was not available. The standard checks supplied the result.",
  FELL_BACK_INVALID: "The agent's answer was not valid. The standard checks supplied the result.",
  DISABLED: "Agents were off for this step.",
};

const asText = (a: unknown) => { const s = JSON.stringify(a); return s === "{}" ? "" : s; };
type Claim = { category: string; item: string; note?: string };

/** What each agent did, step by step. Everything dynamic is rendered as text; the agent's own words are labelled unverified. */
export function AgentActivity({ runs }: { runs: CaseDetail["agent_runs"] }) {
  return (
    <section aria-labelledby="agent-h">
      <h2 id="agent-h">Agent activity</h2>
      {runs.length === 0 && <p>No agent was used for this case.</p>}
      {runs.map((r: Run, i) => {
        const rec = (r.reconciliation ?? {}) as { confirmed?: Claim[]; added?: Claim[]; discarded?: Claim[]; replaced?: { option: string; reason: string }[];
          overridden?: { field: string; agent: string; standard: string }[] };
        return (
          <div className="panel" key={i}>
            <h3>{words(r.agent)} agent ({r.model})</h3>
            <p>{r.outcome === "COMPLETED" ? `Completed in ${r.steps.length} steps (${r.seconds} s).` : OUTCOME_TEXT[r.outcome] ?? r.outcome}</p>
            {r.steps.length > 0 && (
              <ol>
                {r.steps.map((s) => (
                  <li key={s.n}>
                    Step {s.n}: <code>{s.tool ?? "(no tool)"}{asText(s.args) && `(${asText(s.args)})`}</code>
                    {!s.allowed && <strong> Refused: {s.tool} is not a tool this agent may use.</strong>}
                    <div>Result: {s.result_summary}</div>
                    {s.rationale && <div>The agent's words, unverified: {s.rationale}</div>}
                  </li>
                ))}
              </ol>
            )}
            {(rec.confirmed ?? []).map((c, k) => <div key={`c${k}`}>Confirmed by the checks: {c.category} {c.item}</div>)}
            {(rec.added ?? []).map((c, k) => <div key={`a${k}`}>Missed by the agent, added by the checks: {c.category} {c.item}</div>)}
            {(rec.discarded ?? []).map((c, k) => <div key={`d${k}`}>Claimed by the agent, not confirmed: {c.category} {c.item}</div>)}
            {(rec.replaced ?? []).map((c, k) => <div key={`r${k}`}>Agent explanation replaced by a standard sentence: {c.option} ({c.reason})</div>)}
            {(rec.overridden ?? []).map((c, k) => <div key={`o${k}`}>The agent said {c.field} = {c.agent}; the standard checks' value {c.standard} was used.</div>)}
          </div>
        );
      })}
    </section>
  );
}
