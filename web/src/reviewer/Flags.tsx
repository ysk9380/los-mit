import type { Finding } from "../api/types";
import { words } from "./format";

const SOURCE: Record<string, string> = { CHECKS: "checks", AGENT: "agent", BOTH: "agent and checks" };

/** Flags come before the recommendation. Everything dynamic is rendered as text; quoted document text is data. */
export function Flags({ findings }: { findings: Finding[] }) {
  const flags = findings.filter((f) => f.requires_ack);
  const others = findings.filter((f) => !f.requires_ack);
  return (
    <section aria-labelledby="flags-h">
      <h2 id="flags-h">Flags for you to acknowledge</h2>
      {flags.length === 0 && <p>No open flags.</p>}
      {flags.map((f) => (
        <div className="flag" key={f.id} role="group" aria-label={`Flag ${f.id}: ${words(f.kind)}`}>
          <strong>{words(f.kind)}</strong> <span>({f.id})</span>
          {f.kind === "INSTRUCTION_FLAG" ? (
            <>
              <div>Instruction-like text was found in {f.document_type}{f.page_citation ? `, page ${f.page_citation}` : ""}.
                It was treated as data and ignored: it changed nothing.</div>
              <q>{f.quoted_text}</q>
            </>
          ) : (
            <div>{f.detail}{f.page_citation ? ` (${f.document_type}, page ${f.page_citation})` : ""}</div>
          )}
          <div>Found by: {SOURCE[f.source] ?? f.source}</div>
          {f.acknowledged_by && <div>Acknowledged by {f.acknowledged_by}.</div>}
        </div>
      ))}
      {others.length > 0 && (
        <>
          <h3>Other findings</h3>
          <ul>{others.map((f) => <li key={f.id}>{words(f.kind)}: {f.detail}. Found by: {SOURCE[f.source] ?? f.source}</li>)}</ul>
        </>
      )}
    </section>
  );
}
