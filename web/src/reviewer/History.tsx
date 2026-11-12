import type { CaseDetail } from "../api/types";
import { words } from "./format";

export function History({ reviews }: { reviews: CaseDetail["reviews"] }) {
  if (reviews.length === 0) return null;
  return (
    <section aria-labelledby="his-h">
      <h2 id="his-h">Review history</h2>
      <ol>
        {reviews.map((r) => (
          <li key={r.id}><strong>{words(r.stage)} review</strong> by {r.reviewer} on {r.created_at}: {words(r.decision)}
            {r.chosen_option ? ` (${words(r.chosen_option)})` : ""}. Reason: {r.reason}</li>
        ))}
      </ol>
    </section>
  );
}
