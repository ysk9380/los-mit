import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { ApiError, call } from "../api/errors";
import { remember } from "./memory";

export const NOT_FOUND_MESSAGE = "We could not find that loan. Check the number and try again.";

export function BorrowerHome() {
  const nav = useNavigate();
  const [loan, setLoan] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [existing, setExisting] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ref, setRef] = useState("");
  const [loan2, setLoan2] = useState("");

  async function start(e: FormEvent) {
    e.preventDefault();
    setError(null); setExisting(null);
    if (!/^\d+$/.test(loan.trim())) { setError("Enter your loan number using digits only."); return; }
    setBusy(true);
    try {
      const lookup = await call(api.POST("/borrower/lookup", { body: { loan_number: loan.trim() } }));
      remember("loan", loan.trim());
      if (lookup.existing_case_ref) setExisting(lookup.existing_case_ref);
      else nav("/borrower/apply", { state: { loan: loan.trim(), lookup } });
    } catch (err) {
      setError(err instanceof ApiError && err.code === "CASE_NOT_FOUND" ? NOT_FOUND_MESSAGE : (err as ApiError).message);
    } finally { setBusy(false); }
  }

  function back(e: FormEvent) {
    e.preventDefault();
    if (!ref.trim() || !/^\d+$/.test(loan2.trim())) return;
    remember("loan", loan2.trim());
    nav(`/borrower/case/${encodeURIComponent(ref.trim())}`);
  }

  return (
    <>
      <h1>Ask for help with your mortgage</h1>
      <form onSubmit={start} noValidate>
        <label htmlFor="loan">Loan number</label>
        <input id="loan" inputMode="numeric" value={loan} onChange={(e) => setLoan(e.target.value)} aria-describedby="loan-error" />
        <div id="loan-error" role="alert">{error && <div className="field-error">{error}</div>}</div>
        <p><button className="primary" type="submit" disabled={busy}>Continue</button></p>
      </form>
      {existing && (
        <p role="status" className="panel">A case already exists for this loan. Your case reference is <strong>{existing}</strong>.{" "}
          <Link to={`/borrower/case/${existing}`}>View its status</Link></p>
      )}
      <h2>Already asked? See where your case stands</h2>
      <form onSubmit={back}>
        <label htmlFor="ref">Case reference</label>
        <input id="ref" value={ref} onChange={(e) => setRef(e.target.value)} />
        <label htmlFor="loan2">Loan number for your existing case</label>
        <input id="loan2" inputMode="numeric" value={loan2} onChange={(e) => setLoan2(e.target.value)} />
        <p><button type="submit">View status</button></p>
      </form>
    </>
  );
}
