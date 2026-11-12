import type { CaseDetail } from "../api/types";
import { words } from "./format";

type Draft = NonNullable<CaseDetail["draft"]>;

export function Citations({ draft }: { draft: Draft | null | undefined }) {
  if (!draft || draft.citations.length === 0) return null;
  return (
    <section aria-labelledby="cit-h">
      <h2 id="cit-h">Where the facts came from</h2>
      <ul>{draft.citations.map((c, i) => <li key={i}>{words(c.fact)}: {words(c.document_type)}, page {c.page}</li>)}</ul>
    </section>
  );
}
