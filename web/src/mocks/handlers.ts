import { http, HttpResponse, type RequestHandler } from "msw";
import { LOANS, LOOKUP, borrowerView, state } from "./fixtures";
import { decide, rerun } from "./decision";
import { listEntry, loanFor, rv } from "./reviewer-fixtures";

const notFound = () => HttpResponse.json({ error: { code: "CASE_NOT_FOUND", message: "case not found", detail: {} } }, { status: 404 });
const invalid = (loc: string[], msg: string) =>
  HttpResponse.json({ error: { code: "INVALID_REQUEST", message: "the request is not valid", detail: { errors: [{ loc, msg }] } } }, { status: 422 });

export const borrowerHandlers: RequestHandler[] = [
  http.post("/api/borrower/lookup", async ({ request }) => {
    const { loan_number } = (await request.json()) as { loan_number: string };
    const ref = LOANS[loan_number];
    if (!ref) return notFound();
    return HttpResponse.json({ ...LOOKUP, existing_case_ref: state.cases[ref] ? ref : null });
  }),
  http.post("/api/borrower/cases", async ({ request }) => {
    const b = (await request.json()) as { loan_number: string; statement: { hardship_start_date: string }; attach: string[] };
    const ref = LOANS[b.loan_number];
    if (!ref) return notFound();
    if (state.cases[ref]) return HttpResponse.json({ error: { code: "RUN_EXISTS", message: "a case already exists for this loan", detail: { case_ref: ref } } }, { status: 409 });
    if (b.statement.hardship_start_date > LOOKUP.as_of_date) return invalid(["body", "statement", "hardship_start_date"], "the start date cannot be in the future");
    state.cases[ref] = { loan: b.loan_number, attached: b.attach.filter((t) => LOOKUP.required_documents.some((d) => d.document_type === t)) };
    return HttpResponse.json(borrowerView(ref), { status: 201 });
  }),
  http.get("/api/borrower/cases/:ref", ({ request, params }) => {
    const loan = new URL(request.url).searchParams.get("loan_number") ?? "";
    const ref = params.ref as string;
    if (LOANS[loan] !== ref || !state.cases[ref]) return notFound();
    state.fetches += 1;
    return HttpResponse.json(borrowerView(ref));
  }),
  http.post("/api/borrower/cases/:ref/documents", async ({ request, params }) => {
    const b = (await request.json()) as { loan_number: string; document_type: string };
    const ref = params.ref as string;
    if (LOANS[b.loan_number] !== ref || !state.cases[ref]) return notFound();
    const view = borrowerView(ref);
    if (view.status !== "NEEDS_MORE") return HttpResponse.json({ error: { code: "WRONG_STATE", message: "this case is closed to changes", detail: {} } }, { status: 409 });
    if (!view.uploadable.some((u) => u.document_type === b.document_type)) return invalid(["body", "document_type"], "that document is not needed for this case");
    const c = state.cases[ref];
    if (!c.attached.includes(b.document_type)) c.attached.push(b.document_type);
    c.stale = c.stale?.filter((t) => t !== b.document_type);
    c.unreadable = c.unreadable?.filter((t) => t !== b.document_type);
    return HttpResponse.json(borrowerView(ref));
  }),
];

export const reviewerHandlers: RequestHandler[] = [
  http.get("/api/cases", () => {
    const all = rv.order.map((id, i) => listEntry(rv.cases[id], i));
    const waiting = all.filter((e) => e.waits_on_person);
    return HttpResponse.json({ cases: [...waiting, ...all.filter((e) => !e.waits_on_person)] });
  }),
  http.get("/api/cases/:id/loan", ({ params }) => (rv.cases[params.id as string] ? HttpResponse.json(loanFor(params.id as string)) : notFound())),
  http.get("/api/cases/:id", ({ params }) => {
    const c = rv.cases[params.id as string];
    return c ? HttpResponse.json(c) : notFound();
  }),
  http.post("/api/cases/:id/decision", async ({ params, request }) => {
    const c = rv.cases[params.id as string];
    return c ? decide(c, (await request.json()) as Parameters<typeof decide>[1]) : notFound();
  }),
  http.post("/api/cases/:id/ask", async ({ params, request }) => {
    if (!rv.cases[params.id as string]) return notFound();
    const b = (await request.json()) as { reviewer: string; question: string };
    const a = rv.asks.shift() ?? { answerable: true, answer: "FHA-ELIG-002 sets the partial claim amount.", verified: true, citations: [{ kind: "RULE", ref: "FHA-ELIG-002" }], steps: [] };
    rv.asked.push(b);
    return a.status ? HttpResponse.json({ error: { code: a.code, message: a.message, detail: {} } }, { status: a.status }) : HttpResponse.json(a);
  }),
  http.post("/api/cases/:id/rerun", ({ params }) => {
    const c = rv.cases[params.id as string];
    return c ? rerun(c) : notFound();
  }),
];

export const handlers: RequestHandler[] = [...borrowerHandlers, ...reviewerHandlers];
