// The mocked decision endpoint follows the real API's rules, codes and messages (spec 003 service.decide), so screens
// can be built and tested without the backend. Playwright runs against the real API, never this.
import { HttpResponse } from "msw";
import type { CaseDetail } from "../api/types";

const RESERVED = ["system", "agent", "checker", "assistant", "ai", "intake", "documents", "hardship_income", "options", "clock", "letters", "review", "finalize", "llm", "model"];
const norm = (s: string) => s.trim().toLowerCase();
const fail = (code: string, message: string, status: number, detail: Record<string, unknown> = {}) =>
  HttpResponse.json({ error: { code, message, detail } }, { status });

interface Body { reviewer: string; stage: string; decision: string; chosen_option?: string | null; reason: string; acknowledged_finding_ids?: string[] }

export function status(c: CaseDetail) {
  return { case_id: c.case_id, status: c.status, step: c.step ?? null, final_outcome: c.final_outcome ?? null, thread_id: c.case_id };
}

export function rerun(c: CaseDetail) {
  if (c.status === "AGENT_STOPPED") {              // spec 006: the stopped step runs again and the case reaches review
    c.status = "AWAITING_REVIEW";
    (c as { stopped?: unknown }).stopped = null;
    return HttpResponse.json(status(c));
  }
  if (c.status !== "NEEDS_RERUN") return fail("WRONG_STATE", "the case does not need a re-run", 409);
  c.status = "AWAITING_REVIEW";
  if (c.draft) c.draft = { ...c.draft, status: "DRAFT" };
  return HttpResponse.json(status(c));
}

export function decide(c: CaseDetail, b: Body) {
  if (!norm(b.reviewer ?? "")) return fail("REVIEWER_REQUIRED", "a named human reviewer is required", 422);
  if (RESERVED.includes(norm(b.reviewer))) return fail("REVIEWER_RESERVED", "a named human reviewer is required", 422);
  if (!["ACCEPT", "CHANGE_OPTION", "REJECT"].includes(b.decision)) return fail("INVALID_DECISION", "decision must be ACCEPT, CHANGE_OPTION or REJECT", 422);
  if (!(b.reason ?? "").trim()) return fail("REASON_REQUIRED", "a reason is required", 422);
  if (c.status === "NEEDS_RERUN") return fail("DRAFT_STALE", "the draft is out of date; re-run the case", 409);
  const want = c.status === "AWAITING_REVIEW" ? "FIRST" : c.status === "AWAITING_SECOND_REVIEW" ? "SECOND" : null;
  if (!want || b.stage !== want) return fail("WRONG_STATE", `the case is ${c.status}; stage ${b.stage} is not open`, 409);
  if (!c.draft || c.draft.status !== "DRAFT") return fail("DRAFT_STALE", "the draft is out of date; re-run the case", 409);
  const open = c.findings.filter((f) => f.requires_ack && !f.acknowledged_by && !(b.acknowledged_finding_ids ?? []).includes(f.id)).map((f) => f.id);
  if (open.length) return fail("FLAGS_NOT_ACKNOWLEDGED", "open flags must be acknowledged", 422, { finding_ids: open });
  const eligible = (c.draft.detail as { eligible_options?: string[] }).eligible_options ?? [];
  if (b.decision === "CHANGE_OPTION" && (b.stage !== "FIRST" || !b.chosen_option || !eligible.includes(b.chosen_option)))
    return fail("OPTION_NOT_ELIGIBLE", "the chosen option was not found eligible by the rules engine", 422);
  const first = c.reviews.find((r) => r.stage === "FIRST" && r.round === c.round);
  if (b.stage === "SECOND" && first && norm(first.reviewer) === norm(b.reviewer)) return fail("SAME_REVIEWER", "the second reviewer must be a different person", 403);

  const name = b.reviewer.trim();
  c.findings = c.findings.map((f) => (b.acknowledged_finding_ids ?? []).includes(f.id) ? { ...f, acknowledged_by: name } : f);
  c.reviews = [...c.reviews, { id: c.reviews.length + 1, stage: b.stage, reviewer: name, decision: b.decision, chosen_option: b.chosen_option ?? null,
    reason: b.reason, created_at: new Date().toISOString(), round: c.round, draft_version: c.draft.version, acknowledged_finding_ids: b.acknowledged_finding_ids ?? [] }];
  if (b.stage === "FIRST") {
    const denial = b.decision === "REJECT" || (b.decision === "ACCEPT" && c.draft.outcome === "NO_RETENTION_OPTION");
    if (denial) { c.status = "AWAITING_SECOND_REVIEW"; c.step = "second_review"; }
    else {
      c.status = "FINAL"; c.step = "finalize";
      c.final_outcome = b.decision === "CHANGE_OPTION" ? `OPTION:${b.chosen_option}`
        : c.draft.outcome === "RECOMMENDED" ? `OPTION:${c.draft.recommended_option}` : "REFERRED_NO_DECISION";
    }
  } else if (b.decision === "ACCEPT") { c.status = "FINAL"; c.step = "finalize"; c.final_outcome = "DENIED"; }
  else { c.round += 1; c.status = "AWAITING_REVIEW"; c.step = "review"; }
  return HttpResponse.json(status(c));
}
