import type { CaseDetail } from "../api/types";
import { words } from "./format";

/** Letters are drafts. There is no control to send one: nothing in this app can. */
export function Letters({ letters }: { letters: CaseDetail["letters"] }) {
  if (letters.length === 0) return null;
  return (
    <section aria-labelledby="let-h">
      <h2 id="let-h">Draft letters</h2>
      {letters.map((l, i) => (
        <div key={i}>
          <h3>{words(l.letter_type)} <span className="badge warn">DRAFT, not sent</span></h3>
          <div className="draft-letter">{l.body}</div>
        </div>
      ))}
    </section>
  );
}
