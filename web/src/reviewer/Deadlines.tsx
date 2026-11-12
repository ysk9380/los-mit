import type { CaseDetail } from "../api/types";
import { words } from "./format";

export function Deadlines({ deadlines }: { deadlines: CaseDetail["deadlines"] }) {
  if (deadlines.length === 0) return null;
  return (
    <section aria-labelledby="dl-h">
      <h2 id="dl-h">Compliance deadlines</h2>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Deadline</th><th>Due</th><th>Status</th><th>Source rule</th></tr></thead>
          <tbody>
            {deadlines.map((d) => (
              <tr key={d.name}><td>{words(d.name)}</td><td>{d.due_date ?? "cannot compute"}</td><td>{words(d.status)}</td><td>{d.source_rule_id}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
