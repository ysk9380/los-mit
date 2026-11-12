import type { CaseDetail } from "../api/types";

export function StatementVsRecord({ rows }: { rows: CaseDetail["statement_vs_record"] }) {
  if (rows.length === 0) return null;
  return (
    <section aria-labelledby="st-h">
      <h2 id="st-h">What the borrower stated, beside the record</h2>
      <p>The borrower's typed values are an unverified statement. They do not change the recommendation.</p>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Field</th><th>Stated</th><th>On record</th><th>Match</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.field}><td>{r.label}</td><td>{r.stated}</td><td>{r.on_record}</td><td>{r.matches ? "matches" : "differs"}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
