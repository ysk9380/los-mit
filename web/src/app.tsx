import { Link, Route, Routes } from "react-router-dom";
import { BorrowerHome } from "./borrower/BorrowerHome";
import { CaseStatus } from "./borrower/CaseStatus";
import { IntakeForm } from "./borrower/IntakeForm";
import { CaseDetail } from "./reviewer/CaseDetail";
import { CaseList } from "./reviewer/CaseList";
import { LoanDetail } from "./reviewer/LoanDetail";
import { ErrorBoundary } from "./ErrorNotice";

function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <div className="banner" role="note">
        Demo with synthetic data only. There is no real login: a borrower returns with a case reference and loan
        number, and a reviewer types a name that is not authenticated. Letters are drafts and are never sent.
      </div>
      <nav className="nav" aria-label="Main">
        <Link to="/">Home</Link>
        <Link to="/borrower">Borrower portal</Link>
        <Link to="/reviewer">Reviewer workbench</Link>
      </nav>
      <main>{children}</main>
    </>
  );
}

function Landing() {
  return (
    <>
      <h1>Loss mitigation demo</h1>
      <p>Two areas share one system. The borrower asks for help; a reviewer decides. Nothing is final without a named reviewer.</p>
      <ul>
        <li><Link to="/borrower">Borrower portal</Link>: ask for help and see where your case stands</li>
        <li><Link to="/reviewer">Reviewer workbench</Link>: review the system's recommendation and decide</li>
      </ul>
    </>
  );
}

export function App() {
  return (
    <Layout>
      <ErrorBoundary>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/borrower" element={<BorrowerHome />} />
        <Route path="/borrower/apply" element={<IntakeForm />} />
        <Route path="/borrower/case/:ref" element={<CaseStatus />} />
        <Route path="/reviewer" element={<CaseList />} />
        <Route path="/reviewer/case/:id" element={<CaseDetail />} />
        <Route path="/reviewer/loan/:id" element={<LoanDetail />} />
        <Route path="*" element={<p>That page does not exist.</p>} />
      </Routes>
      </ErrorBoundary>
    </Layout>
  );
}
