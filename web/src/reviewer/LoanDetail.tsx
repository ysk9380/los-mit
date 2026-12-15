import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import type { LoanView } from "../api/types";
import { words } from "./format";

/** The loan behind a case, read-only, opened in its own tab from the reviewer's case list. Every field of the
 * servicing record is shown, grouped; values are formatted, never recomputed (no totals or projections). */

type Rec = Record<string, unknown>;

const MONEY = /(amount|balance|_upb|upb$|payments?$|_pi$|piti|value$|fees?$|_fee_assessed|tax|insurance|dues|income|expenses|assets|arrearage|advance|shortage|reinstate|^total_|_total$|scheduled_|amount_paid|premium|claim_total|capitalizable|monthly_gross)/;
const RATE = /(interest_rate|ltv|cltv|dti|arm_margin|_cap$|fee_rate)/;
const NOT_MONEY = /(count|months|term|score|year|days|units|square|number|_id$|code|type|method|status|date|source|_ts$)/;

export function fmt(key: string, v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "number") {
    if (RATE.test(key) && Math.abs(v) < 1) return `${(v * 100).toFixed(3).replace(/0+$/, "").replace(/\.$/, "")}%`;
    if (MONEY.test(key) && !NOT_MONEY.test(key)) return v.toLocaleString("en-US", { style: "currency", currency: "USD" });
    return String(v);
  }
  if (typeof v === "object") return JSON.stringify(v);
  const s = String(v);
  // enum codes read as words (PAID_LATE -> Paid late; any *status* value); short codes such as MI or FNMA stay as they are
  return /^[A-Z][A-Z0-9_]*$/.test(s) && (s.includes("_") || /status/.test(key)) ? words(s) : s;
}

const ACRONYMS: [RegExp, string][] = [
  [/\bmtmltv\b/i, "mark-to-market LTV"], [/\bupb\b/i, "UPB"], [/\bpiti\b/i, "PITI"], [/\bpi\b/i, "P&I"], [/\bmi\b/i, "MI"],
  [/\bcltv\b/i, "CLTV"], [/\bltv\b/i, "LTV"], [/\barm\b/i, "ARM"], [/\bfha\b/i, "FHA"], [/\bhud\b/i, "HUD"], [/\bcfpb\b/i, "CFPB"],
  [/\bscra\b/i, "SCRA"], [/\bmers\b/i, "MERS"], [/\bdti\b/i, "DTI"], [/\bfico\b/i, "FICO"], [/\bmba\b/i, "MBA"], [/\bspoc\b/i, "SPOC"],
  [/\bapn\b/i, "APN"], [/\bfema\b/i, "FEMA"], [/\bfips\b/i, "FIPS"], [/\bssn\b/i, "SSN"], [/\bocr\b/i, "OCR"], [/\bhoa\b/i, "HOA"],
  [/\bdpd\b/i, "DPD"], [/\bots\b/i, "OTS"], [/\bml\b/i, "ML"], [/\bid\b/i, "ID"],
];
const label = (k: string) => {
  const t = ACRONYMS.reduce((acc, [re, to]) => acc.replace(new RegExp(re.source, "gi"), to), words(k));
  return t.charAt(0).toUpperCase() + t.slice(1);
};

// Loan fields grouped for reading; a field matching no group goes under "Terms and origination".
const GROUPS: [string, RegExp][] = [
  ["Balances and payment", /^(current_|monthly_|escrow|.*_balance$|accrued_late_fees|total_|.*arrearage$|suspense|corporate_advance|mod_capitalizable|payment_frequency|next_payment_due_date|annual_)/],
  ["Delinquency", /^(days_past_due|months_past_due|delinquency_|first_unpaid|last_paid|last_payment|hud_oldest|dpd_)/],
  ["Default, legal and protections", /^(foreclosure_|bankruptcy_|first_legal|state_foreclosure|litigation|cease_and_desist|attorney_|scra_|cfpb_|third_party|hud_ml_)/],
  ["Adjustable rate", /^arm_/],
  ["Investor and servicing", /^(investor_|servicer_|servicing_|pool_|agency_|remittance|subserviced|spoc_|mers_|prior_servicer|fha_case|mi_company|lien_)/],
  ["Prior workouts on the loan", /^prior_/],
];

function groupLoan(loan: Rec): [string, [string, unknown][]][] {
  const out = new Map<string, [string, unknown][]>(GROUPS.map(([g]) => [g, []]));
  out.set("Terms and origination", []);
  for (const [k, v] of Object.entries(loan).sort(([a], [b]) => a.localeCompare(b))) {
    const g = GROUPS.find(([, re]) => re.test(k))?.[0] ?? "Terms and origination";
    out.get(g)!.push([k, v]);
  }
  return [...out.entries()].filter(([, rows]) => rows.length > 0);
}

function Facts({ rec, skip = [] }: { rec: Rec; skip?: string[] }) {
  const rows = Object.entries(rec).filter(([k]) => !skip.includes(k));
  return (
    <dl className="facts">
      {rows.map(([k, v]) => (<div key={k}><dt>{label(k)}</dt><dd>{fmt(k, v)}</dd></div>))}
    </dl>
  );
}

function Table({ rows, caption }: { rows: Rec[]; caption: string }) {
  if (rows.length === 0) return <p className="muted">None on record.</p>;
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))].filter((k) => !["case_id", "loan_number"].includes(k));
  return (
    <div className="scroll-x">
      <table className="nested"><caption className="sr-only">{caption}</caption>
        <thead><tr>{cols.map((c) => <th key={c} scope="col">{label(c)}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{fmt(c, r[c])}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

const PAY_COLS = ["due_date", "scheduled_pi", "scheduled_escrow", "scheduled_mi", "scheduled_total", "amount_paid", "paid_date",
  "payment_method", "late_fee_assessed", "status_at_month_end", "months_delinquent_at_month_end"] as const;
const PAY_BADGE: Record<string, string> = { PAID_ON_TIME: "ok", PAID: "ok", PAID_LATE: "warn", PARTIAL: "warn", MISSED: "bad", UNPAID: "bad" };

export function LoanDetail() {
  const { id = "" } = useParams();
  const [v, setV] = useState<LoanView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try { setV(await call(api.GET("/cases/{case_id}/loan", { params: { path: { case_id: id } } }))); setError(null); }
      catch (e) { const a = e as ApiError; setError(a.code === "CASE_NOT_FOUND" ? "We could not find that case." : a.message); }
    })();
  }, [id]);

  if (error) return <><h1>Loan for case {id}</h1><div role="alert" className="field-error">{error}</div></>;
  if (!v) return <p>Loading the loan…</p>;
  const loan = v.loan as Rec;
  const names = v.borrowers.map((b) => String((b as Rec).full_name ?? "")).filter(Boolean).join(" and ");
  const key: [string, string][] = [
    ["Unpaid principal balance", fmt("current_upb", loan.current_upb)],
    ["Interest rate", fmt("current_interest_rate", loan.current_interest_rate)],
    ["Monthly P&I", fmt("current_pi_payment", loan.current_pi_payment)],
    ["Monthly PITI", fmt("current_piti", loan.current_piti)],
    ["Days past due", fmt("days_past_due", loan.days_past_due)],
    ["Total to reinstate", fmt("total_amount_to_reinstate", loan.total_amount_to_reinstate)],
    ["Investor", fmt("investor", (v.case as Rec).investor)],
    ["Maturity", fmt("maturity_date", loan.maturity_date)],
  ];

  return (
    <>
      <h1>Loan {v.loan_number}</h1>
      <p className="muted">Case {v.case_id}{names && <> · {names}</>} · synthetic servicing record, read-only</p>
      <dl className="facts key">{key.map(([k, val]) => <div key={k}><dt>{k}</dt><dd>{val}</dd></div>)}</dl>

      <section aria-labelledby="pay-h">
        <h2 id="pay-h">Payment schedule and history</h2>
        <p className="muted">Each installment as the servicer recorded it: what was due and what was paid. Oldest first.</p>
        <div className="scroll-x">
          <table className="nested payments">
            <thead><tr>{PAY_COLS.map((c) => <th key={c} scope="col">{label(c)}</th>)}</tr></thead>
            <tbody>{v.payments.map((p) => {
              const r = p as unknown as Rec;
              return (<tr key={p.due_date}>{PAY_COLS.map((c) => <td key={c}>{c === "status_at_month_end" && r[c]
                ? <span className={`badge ${PAY_BADGE[String(r[c])] ?? "info"}`}>{fmt(c, r[c])}</span> : fmt(c, r[c])}</td>)}</tr>);
            })}</tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="loan-h">
        <h2 id="loan-h">Loan</h2>
        {groupLoan(loan).map(([g, rows]) => (
          <details key={g} open={g === "Balances and payment" || g === "Delinquency"} className="panel">
            <summary><strong>{g}</strong> <span className="muted">({rows.length})</span></summary>
            <Facts rec={Object.fromEntries(rows)} skip={["case_id"]} />
          </details>
        ))}
      </section>

      <section aria-labelledby="bor-h">
        <h2 id="bor-h">Borrowers</h2>
        {v.borrowers.map((b) => { const r = b as Rec; return (
          <div className="panel" key={String(r.borrower_id)}><h3>{String(r.full_name)} <span className="muted">({fmt("borrower_role", r.borrower_role)})</span></h3>
            <Facts rec={r} skip={["case_id", "loan_number", "full_name"]} /></div>); })}
      </section>

      <section aria-labelledby="prop-h"><h2 id="prop-h">Property</h2>
        {v.property ? <Facts rec={v.property as Rec} skip={["loan_number"]} /> : <p className="muted">None on record.</p>}</section>
      <section aria-labelledby="app-h"><h2 id="app-h">Application as submitted</h2><Facts rec={v.application as Rec} skip={["case_id", "loan_number"]} /></section>
      <section aria-labelledby="inc-h"><h2 id="inc-h">Income</h2><Table rows={v.income as Rec[]} caption="Income lines" /></section>
      <section aria-labelledby="pw-h"><h2 id="pw-h">Prior workouts</h2><Table rows={v.prior_workouts as Rec[]} caption="Prior workouts" /></section>
      <section aria-labelledby="cmp-h"><h2 id="cmp-h">Compliance dates</h2><Facts rec={v.compliance as Rec} skip={["case_id"]} /></section>
      <section aria-labelledby="doc-h"><h2 id="doc-h">Documents on file</h2><Table rows={v.documents as Rec[]} caption="Documents" /></section>
      <section aria-labelledby="case-h"><h2 id="case-h">Case record</h2><Facts rec={v.case as Rec} /></section>
    </>
  );
}
