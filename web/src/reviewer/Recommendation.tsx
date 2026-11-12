import type { CaseDetail } from "../api/types";
import { words } from "./format";

type Draft = NonNullable<CaseDetail["draft"]>;

export function Recommendation({ draft }: { draft: Draft | null | undefined }) {
  if (!draft) return <section><h2>Recommendation</h2><p>No draft yet: the case is waiting for documents.</p></section>;
  const d = draft.detail as { eligible_options?: string[]; cannot_decide_reason?: string; missing_inputs?: { fact: string; reason?: string }[];
    explanations?: { option: string; outcome: string; rule_ids: string[]; summary: string; source: string }[] };
  return (
    <section aria-labelledby="rec-h">
      <h2 id="rec-h">Recommendation</h2>
      {draft.status === "STALE" && <p className="field-error" role="alert">This draft is out of date: something changed after it was built. Re-run the case.</p>}
      {draft.outcome === "RECOMMENDED" && <p><strong>Recommended option: {words(draft.recommended_option)}</strong></p>}
      {draft.outcome === "NO_RETENTION_OPTION" && <p><strong>No retention option is available.</strong> Accepting this is a denial and needs a second reviewer.</p>}
      {draft.outcome === "CANNOT_DECIDE" && (
        <p><strong>The system cannot decide</strong>: {words(d.cannot_decide_reason)}.{" "}
          {(d.missing_inputs ?? []).map((m) => `Missing: ${words(m.fact)}.`).join(" ")}</p>
      )}
      {draft.outcome === "OUT_OF_SCOPE" && <p><strong>Out of scope</strong>: the system makes no recommendation for this case.</p>}
      {(d.eligible_options ?? []).length > 0 && <p>Options the rules engine found eligible: {(d.eligible_options ?? []).map(words).join(", ")}.</p>}
      {draft.terms.length > 0 && (
        <div className="scroll-x">
          <table>
            <caption>Figures, each with the rule it came from</caption>
            <thead><tr><th>Figure</th><th>Value</th><th>Rule ID</th><th>Rule-set version</th><th>Status</th></tr></thead>
            <tbody>
              {draft.terms.map((t) => (
                <tr key={t.name}>
                  <td>{words(t.name)}</td><td>{String(t.value)}</td><td>{t.rule_id}</td><td>{t.rule_set_version}</td>
                  <td>{t.unverified ? "unverified" : "confirmed"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p><em>The rule values are illustrative and have not yet been confirmed against the investor guide.</em></p>
        </div>
      )}
      {(d.explanations ?? []).length > 0 && (
        <>
          <h3>Why each option passed or failed</h3>
          <p><em>Generated explanations, each checked against the rules engine's result. A sentence marked "standard" replaced one that did not match.</em></p>
          <ul>
            {(d.explanations ?? []).map((e) => (
              <li key={e.option}>{words(e.option)}: {e.outcome === "PASS" ? "eligible" : e.outcome === "FAIL" ? "not eligible" : "undecidable"}. {e.summary}{" "}
                <span className="badge info">{e.source === "AGENT" ? "agent explanation, checked" : "standard sentence"}</span>
                {e.rule_ids.length > 0 && <> Rules: {e.rule_ids.join(", ")}.</>}</li>
            ))}
          </ul>
        </>
      )}
      <p>Draft status: {draft.status}.</p>
    </section>
  );
}
