import { useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import type { LookupOut } from "../api/types";
import { DocumentUploads } from "./DocumentUploads";
import { remember } from "./memory";

interface Entered { reason: string; start: string; income: string; expenses: string; keep: "" | "yes" | "no"; }
type Errors = Partial<Record<keyof Entered, string>>;

export function validate(v: Entered, asOf: string): Errors {
  const e: Errors = {};
  if (!v.reason) e.reason = "Choose the reason for your hardship.";
  if (!v.start) e.start = "Start date is required.";
  else if (v.start > asOf) e.start = `Start date cannot be after ${asOf}.`;
  const money = (s: string, name: string) => (s.trim() === "" || isNaN(Number(s)) ? `${name} is required and must be a number.` : Number(s) < 0 ? `${name} cannot be negative.` : undefined);
  const inc = money(v.income, "Income"), exp = money(v.expenses, "Expenses");
  if (inc) e.income = inc;
  if (exp) e.expenses = exp;
  if (!v.keep) e.keep = "Say whether you intend to keep the home.";
  return e;
}

export function IntakeForm() {
  const nav = useNavigate();
  const state = useLocation().state as { loan: string; lookup: LookupOut } | null;
  const [v, setV] = useState<Entered>({ reason: "", start: "", income: "", expenses: "", keep: "" });
  const [attached, setAttached] = useState<string[]>([]);
  const [errors, setErrors] = useState<Errors>({});
  const [top, setTop] = useState<{ text: string; ref?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useRef<HTMLFormElement>(null);

  if (!state) return <><h1>Hardship request</h1><p><Link to="/borrower">Start with your loan number</Link></p></>;
  const { loan, lookup } = state;
  const set = (k: keyof Entered) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTop(null);
    const errs = validate(v, lookup.as_of_date);
    setErrors(errs);
    if (Object.keys(errs).length) {
      setTimeout(() => form.current?.querySelector<HTMLElement>("[aria-invalid='true']")?.focus(), 0);
      return;
    }
    setBusy(true);
    try {
      const out = await call(api.POST("/borrower/cases", { body: {
        loan_number: loan, attach: attached,
        statement: { hardship_reason: v.reason, hardship_start_date: v.start, monthly_income: Number(v.income),
          monthly_expenses: Number(v.expenses), keep_home: v.keep === "yes" } } }));
      remember("loan", loan);
      nav(`/borrower/case/${encodeURIComponent(out.case_ref)}`);
    } catch (err) {
      const a = err as ApiError;
      if (a.code === "RUN_EXISTS") setTop({ text: "A case already exists for this loan.", ref: String(a.detail.case_ref ?? "") });
      else if (a.code === "CASE_NOT_FOUND") setTop({ text: "We could not find that loan. Check the number and try again." });
      else setTop({ text: a.message });   // what was typed stays on the page
    } finally { setBusy(false); }
  }

  const err = (k: keyof Entered) => errors[k] && <div id={`${k}-error`} className="field-error">{errors[k]}</div>;
  const inv = (k: keyof Entered) => ({ "aria-invalid": errors[k] ? true : undefined, "aria-describedby": errors[k] ? `${k}-error` : undefined });

  return (
    <>
      <h1>Hardship request</h1>
      <p>Loan {loan}. What you type here is your statement; a reviewer sees it next to our records.</p>
      {top && <div role="alert" className="field-error">{top.text}{top.ref && <> <Link to={`/borrower/case/${top.ref}`}>View case {top.ref}</Link></>}</div>}
      <form ref={form} onSubmit={submit} noValidate>
        <label htmlFor="reason">Reason for your hardship</label>
        <select id="reason" value={v.reason} onChange={set("reason")} {...inv("reason")}>
          <option value="">Choose a reason</option>
          {lookup.hardship_reasons.map((r) => <option key={r.code} value={r.code}>{r.label}</option>)}
        </select>{err("reason")}
        <label htmlFor="start">Start date</label>
        <input id="start" type="date" value={v.start} onChange={set("start")} {...inv("start")} />{err("start")}
        <label htmlFor="income">Monthly income before tax</label>
        <input id="income" inputMode="decimal" value={v.income} onChange={set("income")} {...inv("income")} />{err("income")}
        <label htmlFor="expenses">Monthly living expenses</label>
        <input id="expenses" inputMode="decimal" value={v.expenses} onChange={set("expenses")} {...inv("expenses")} />{err("expenses")}
        <fieldset>
          <legend>Do you intend to keep the home?</legend>
          <label><input type="radio" name="keep" value="yes" checked={v.keep === "yes"} onChange={set("keep")} {...inv("keep")} /> Yes</label>
          <label><input type="radio" name="keep" value="no" checked={v.keep === "no"} onChange={set("keep")} /> No</label>
          {err("keep")}
        </fieldset>
        <DocumentUploads documents={lookup.required_documents} attached={attached}
          onToggle={(t) => setAttached(attached.includes(t) ? attached.filter((x) => x !== t) : [...attached, t])} />
        <p><button className="primary" type="submit" disabled={busy}>Submit request</button></p>
      </form>
    </>
  );
}
