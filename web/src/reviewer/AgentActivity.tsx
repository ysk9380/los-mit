import type { CaseDetail } from "../api/types";
import { ResultView, Value } from "./AgentValue";
import { words } from "./format";

type Run = CaseDetail["agent_runs"][number];

// spec 006: with no standard path, a run that did not complete stopped the case, and the case waits for a re-run
const STOPPED_TEXT: Record<string, string> = {
  STOPPED_STEPS: "The agent was stopped at its step limit. The case is waiting for a re-run.",
  STOPPED_TIME: "The agent was stopped at its time limit. The case is waiting for a re-run.",
  STOPPED_REPEAT: "The agent was stopped because it repeated a call. The case is waiting for a re-run.",
  STOPPED_UNSUPPORTED: "The agent's answer claimed something its own tool results do not support. The case is waiting for a re-run.",
  FELL_BACK_UNAVAILABLE: "The model was not available. The case is waiting for a re-run.",
  FELL_BACK_INVALID: "The agent's answer was not valid. The case is waiting for a re-run.",
  TOOLS_UNAVAILABLE: "The tool server was not available. The case is waiting for a re-run.",
};

// the sentences below belong to cases run before spec 006, when a standard path supplied the result
const OUTCOME_TEXT: Record<string, string> = {
  STOPPED_STEPS: "The agent was stopped at its step limit. The standard checks supplied the result.",
  STOPPED_TIME: "The agent was stopped at its time limit. The standard checks supplied the result.",
  STOPPED_REPEAT: "The agent was stopped because it repeated a call. The standard checks supplied the result.",
  FELL_BACK_UNAVAILABLE: "The model was not available. The standard checks supplied the result.",
  FELL_BACK_INVALID: "The agent's answer was not valid. The standard checks supplied the result.",
  DISABLED: "Agents were off for this step.",
};

type Claim = { category: string; item: string; note?: string };
type Row = { outcome: string; what: string; note: string };

const hasArgs = (a: unknown) => !!a && typeof a === "object" && Object.keys(a as object).length > 0;

/** One row per claim, in the order confirmed, added, discarded, replaced, overridden. */
function claimRows(rec: { accepted?: Claim[]; rejected?: { reason: string }[]; confirmed?: Claim[]; added?: Claim[]; discarded?: Claim[]; replaced?: { option: string; reason: string }[];
  overridden?: { field: string; agent: string; standard: string }[] }): Row[] {
  return [
    ...(rec.accepted ?? []).map((c) => ({ outcome: "Accepted: supported by the tool results", what: `${words(c.category)}: ${c.item}`, note: c.note ?? "" })),
    ...(rec.rejected ?? []).map((c) => ({ outcome: "Rejected: not supported by the tool results", what: "", note: c.reason })),
    ...(rec.confirmed ?? []).map((c) => ({ outcome: "Confirmed by the checks", what: `${words(c.category)}: ${c.item}`, note: c.note ?? "" })),
    ...(rec.added ?? []).map((c) => ({ outcome: "Missed by the agent, added by the checks", what: `${words(c.category)}: ${c.item}`, note: c.note ?? "" })),
    ...(rec.discarded ?? []).map((c) => ({ outcome: "Claimed by the agent, not confirmed", what: `${words(c.category)}: ${c.item}`, note: c.note ?? "" })),
    ...(rec.replaced ?? []).map((c) => ({ outcome: "Agent explanation replaced by a standard sentence", what: c.option, note: c.reason })),
    ...(rec.overridden ?? []).map((c) => ({ outcome: "Agent value replaced by the standard checks' value", what: words(c.field), note: `Agent said ${c.agent}; used ${c.standard}` })),
  ];
}

/** What each agent did, step by step. Everything dynamic is rendered as text; the agent's own words are labelled unverified. */
export function AgentActivity({ runs }: { runs: CaseDetail["agent_runs"] }) {
  return (
    <section aria-labelledby="agent-h">
      <h2 id="agent-h">Agent activity</h2>
      {runs.length === 0 && <p>No agent was used for this case.</p>}
      {runs.map((r: Run, i) => {
        const rows = claimRows((r.reconciliation ?? {}) as Parameters<typeof claimRows>[0]);
        return (
          <div className="panel" key={i}>
            <h3>{words(r.agent)} agent ({r.model}){(r as { attempt?: number }).attempt && (r as { attempt?: number }).attempt! > 1 ? `, attempt ${(r as { attempt?: number }).attempt}` : ""}</h3>
            <p>{r.outcome === "COMPLETED" ? `Completed in ${r.steps.length} steps (${r.seconds} s).`
              : ("accepted" in (r.reconciliation ?? {}) ? STOPPED_TEXT[r.outcome] : OUTCOME_TEXT[r.outcome]) ?? OUTCOME_TEXT[r.outcome] ?? r.outcome}</p>
            {r.steps.length > 0 && (
              <div className="scroll-x">
                <table className="agent-steps">
                  <caption>Steps taken</caption>
                  <thead><tr><th scope="col">Step</th><th scope="col">Tool</th><th scope="col">Arguments</th><th scope="col">Result</th><th scope="col">The agent's words, unverified</th></tr></thead>
                  <tbody>
                    {r.steps.map((s) => (
                      <tr key={s.n}>
                        <td>{s.n}</td>
                        <td><code>{s.tool ?? "(no tool)"}</code>{!s.allowed && <strong> Refused: {s.tool} is not a tool this agent may use.</strong>}</td>
                        <td>{hasArgs(s.args) ? <Value value={s.args as never} /> : <span className="muted">none</span>}</td>
                        <td><ResultView text={s.result_summary} /></td>
                        <td>{s.rationale || <span className="muted">—</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {rows.length > 0 && (
              <div className="scroll-x">
                <table className="agent-claims">
                  <caption>What the standard checks did with the agent's answer</caption>
                  <thead><tr><th scope="col">Result</th><th scope="col">Item</th><th scope="col">Note</th></tr></thead>
                  <tbody>{rows.map((c, k) => <tr key={k}><td>{c.outcome}</td><td>{c.what}</td><td>{c.note || <span className="muted">—</span>}</td></tr>)}</tbody>
                </table>
              </div>
            )}
          </div>
        );
      })}
    </section>
  );
}
