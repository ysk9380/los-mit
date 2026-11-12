import type { CaseDetail } from "../api/types";
import { words } from "./format";

export function CheckerReport({ checker }: { checker: CaseDetail["checker"] }) {
  if (!checker) return null;
  return (
    <section aria-labelledby="chk-h">
      <h2 id="chk-h">Independent checker</h2>
      <p><span className={`badge ${checker.verdict === "AGREES" ? "ok" : "bad"}`}>Checker {checker.verdict === "AGREES" ? "agrees" : "disputes"}</span>{" "}
        ({checker.model})</p>
      <ul>
        {checker.checks.map((c) => (
          <li key={c.name}>{words(c.name)}: <strong>{c.result}</strong>{c.advisory ? " (advisory)" : ""}: {c.detail}</li>
        ))}
      </ul>
    </section>
  );
}
