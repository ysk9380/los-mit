// Names for the generated schema types the screens use. Everything comes from schema.d.ts; nothing is hand-written.
import type { components } from "./schema";

type S = components["schemas"];
export type BorrowerView = S["BorrowerView"];
export type LookupOut = S["LookupOut"];
export type RequiredDoc = S["RequiredDocOut"];
export type StatementIn = S["StatementIn"];
export type CaseDetail = S["CaseDetailOut"];
export type CaseListEntry = S["CaseListEntry"];
export type CaseList = S["CaseList"];
export type Finding = S["FindingOut"];
export type Term = S["TermOut"];
export type DecisionBody = components["schemas"]["DecisionIn"];
export type LoanView = S["LoanView"];
