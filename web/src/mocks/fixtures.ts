// Fixtures and in-memory state for the mocked API (mock mode and Vitest). Playwright never uses these.
import type { BorrowerView, LookupOut } from "../api/types";

export const CLEAN_LOAN = "3153581317";
export const CLEAN_REF = "LM-2026-00001";
export const OTHER_LOAN = "5101160183";
export const OTHER_REF = "LM-2026-00002";

const TYPES = ["FORM_710_UBAF", "HARDSHIP_LETTER", "BANK_STATEMENT_M1", "BANK_STATEMENT_M2", "IRS_4506C", "PAYSTUB_1", "PAYSTUB_2"];
export const label = (t: string) => t.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());

export const LOOKUP: LookupOut = {
  required_documents: TYPES.map((t) => ({ document_type: t, label: label(t), sample_file_name: `${t.toLowerCase()}.pdf` })),
  hardship_reasons: [
    { code: "REDUCED_INCOME", label: "Reduced income" },
    { code: "UNEMPLOYMENT", label: "Unemployment" },
    { code: "DISASTER", label: "Disaster" },
  ],
  as_of_date: "2026-10-15",
  existing_case_ref: null,
};

export const LOANS: Record<string, string> = { [CLEAN_LOAN]: CLEAN_REF, [OTHER_LOAN]: OTHER_REF };

export interface MockCase { loan: string; attached: string[]; stale?: string[]; unreadable?: string[]; }
export const state: { cases: Record<string, MockCase>; decided: Set<string>; fetches: number } = { cases: {}, decided: new Set(), fetches: 0 };
export const resetMockState = () => { state.cases = {}; state.decided = new Set(); state.fetches = 0; };

const TEXT: Record<string, [string, string]> = {
  RECEIVED: ["Received", "We received your request and are checking that we have everything we need."],
  NEEDS_MORE: ["We need more from you", "Please send the items listed below so that we can continue."],
  UNDER_REVIEW: ["Under review", "We have everything we need. A person is reviewing your case and we will contact you about next steps."],
  DECISION_MADE: ["Decision made", "A decision has been made on your case. We will contact you about next steps."],
};

const REASON_TEXT: Record<string, (l: string) => string> = {
  MISSING: (l) => `We have not received your ${l}.`,
  STALE: (l) => `Your ${l} is too old. Please send a newer one.`,
  UNREADABLE: (l) => `We could not read your ${l}. Please send a clearer copy.`,
};

export function borrowerView(ref: string): BorrowerView {
  const c = state.cases[ref];
  const decided = state.decided.has(ref);
  const reasonOf = (t: string) => (c.stale?.includes(t) ? "STALE" : c.unreadable?.includes(t) ? "UNREADABLE" : !c.attached.includes(t) ? "MISSING" : null);
  const asked = TYPES.filter((t) => reasonOf(t));
  const status = decided ? "DECISION_MADE" : asked.length ? "NEEDS_MORE" : "UNDER_REVIEW";
  const [headline, message] = TEXT[status];
  return {
    case_ref: ref, status, headline, message,
    requests: asked.map((t) => ({ document_type: t, label: label(t), reason: reasonOf(t)!, text: REASON_TEXT[reasonOf(t)!](label(t)) })),
    can_upload: status === "NEEDS_MORE",
    uploadable: status === "NEEDS_MORE" ? asked.map((t) => ({ document_type: t, label: label(t), sample_file_name: `${t.toLowerCase()}.pdf` })) : [],
    received: c.attached.filter((t) => !reasonOf(t)).map((t) => ({ document_type: t, label: label(t) })),
  };
}
