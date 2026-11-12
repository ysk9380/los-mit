import { screen, within } from "@testing-library/react";
import { FLAG_INSTRUCTION, detail, putCase, scenarios } from "../src/mocks/reviewer-fixtures";
import { renderApp } from "./helpers";

const before = (a: HTMLElement, b: HTMLElement) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);

test("flags are shown before the recommendation, and the instruction flag is labelled as ignored data", async () => {
  putCase(scenarios.injection_flag("LM-2026-00011"));
  renderApp("/reviewer/case/LM-2026-00011");
  const flags = await screen.findByRole("heading", { name: /Flags for you to acknowledge/ });
  const rec = screen.getByRole("heading", { name: "Recommendation" });
  expect(before(flags, rec)).toBe(true);
  const flag = screen.getByRole("group", { name: /Flag F-1/ });
  expect(within(flag).getByText(/HARDSHIP_LETTER, page p1/)).toBeInTheDocument();
  expect(within(flag).getByText(/treated as data and ignored/)).toBeInTheDocument();
  expect(within(flag).getByText(FLAG_INSTRUCTION.quoted_text!)).toBeInTheDocument();
});

test("a recommendation shows each figure with its rule ID, rule-set version and an unverified marker", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  renderApp("/reviewer/case/LM-2026-00001");
  await screen.findByText(/Recommended option: Fha standalone partial claim/);
  const row = screen.getByRole("row", { name: /Post workout payment/ });
  expect(within(row).getByText("2031.91")).toBeInTheDocument();
  expect(within(row).getByText("FHA-ELIG-002")).toBeInTheDocument();
  expect(within(row).getByText("2025.12")).toBeInTheDocument();
  expect(within(row).getByText("unverified")).toBeInTheDocument();
  expect(screen.getByText(/illustrative and have not yet been confirmed/)).toBeInTheDocument();
});

test("citations name the document and page", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  renderApp("/reviewer/case/LM-2026-00001");
  expect(await screen.findByText(/Evaluation income: Paystub 1, page p1/)).toBeInTheDocument();
  expect(screen.getByText(/Hardship class: Form 710 ubaf, page p1-p4/)).toBeInTheDocument();
});

test("the checker verdict and each check are shown; a dispute names the figure beside the recommendation", async () => {
  putCase(scenarios.checker_dispute("LM-2026-00012"));
  renderApp("/reviewer/case/LM-2026-00012");
  expect(await screen.findByText("Checker disputes")).toBeInTheDocument();
  expect(screen.getAllByText(/post_workout_payment: draft 1.00/).length).toBeGreaterThanOrEqual(1);
  expect(screen.getByRole("group", { name: /Checker dispute/ })).toBeInTheDocument();
});

test("deadlines show the due date, status and source rule", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  renderApp("/reviewer/case/LM-2026-00001");
  const row = (await screen.findByRole("row", { name: /Acknowledgment/ }));
  expect(within(row).getByText("2026-10-09")).toBeInTheDocument();
  expect(within(row).getByText("Met")).toBeInTheDocument();
  expect(within(row).getByText(/acknowledgment_business_days/)).toBeInTheDocument();
});

test("every letter is headed DRAFT, not sent and nothing offers to send it", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  renderApp("/reviewer/case/LM-2026-00001");
  expect(await screen.findByText("DRAFT, not sent")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /send|mail|email|deliver/i })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /send|mail|email|deliver/i })).not.toBeInTheDocument();
});

test("the borrower's statement is shown beside the record, labelled as unverified", async () => {
  putCase(detail("LM-2026-00001", { borrower_statement: { statement: {}, submitted_at: "2026-10-09" },
    statement_vs_record: [{ field: "monthly_income", label: "Monthly income", stated: "9000.00", on_record: "9257.76", matches: false },
                          { field: "keep_home", label: "Intends to keep the home", stated: "yes", on_record: "yes", matches: true }] }));
  renderApp("/reviewer/case/LM-2026-00001");
  const row = await screen.findByRole("row", { name: /Monthly income/ });
  expect(within(row).getByText("9000.00")).toBeInTheDocument();
  expect(within(row).getByText("9257.76")).toBeInTheDocument();
  expect(within(row).getByText("differs")).toBeInTheDocument();
  expect(screen.getByText(/unverified statement/)).toBeInTheDocument();
});

test("a cannot-decide case shows the reason and the missing input, with no recommended option", async () => {
  putCase(scenarios.cannot_decide("LM-2026-00181"));
  renderApp("/reviewer/case/LM-2026-00181");
  expect(await screen.findByText(/The system cannot decide/)).toBeInTheDocument();
  expect(screen.getByText(/Missing: Imminent default pass/)).toBeInTheDocument();
  expect(screen.queryByText(/Recommended option/)).not.toBeInTheDocument();
});

test("an out-of-scope case says so and shows its flag", async () => {
  putCase(scenarios.out_of_scope("LM-2026-00201"));
  renderApp("/reviewer/case/LM-2026-00201");
  expect(await screen.findByText(/makes no recommendation for this case/)).toBeInTheDocument();
  expect(screen.getByText(/disposition options are out of scope/)).toBeInTheDocument();
  expect(screen.queryByText(/Recommended option/)).not.toBeInTheDocument();
});

test("document text that looks like markup or script is shown literally and creates no elements", async () => {
  const evil = "<img src=x onerror=alert(1)><script>window.__pwned = true</script><b>bold</b>";
  putCase(detail("LM-2026-00013", { findings: [{ ...FLAG_INSTRUCTION, quoted_text: evil }] }));
  renderApp("/reviewer/case/LM-2026-00013");
  const flag = await screen.findByRole("group", { name: /Flag F-1/ });
  expect(within(flag).getByText(evil)).toBeInTheDocument();
  expect(document.querySelector("img")).toBeNull();
  expect(document.querySelector("script")).toBeNull();
  expect(document.querySelector("b")).toBeNull();
  expect((window as unknown as { __pwned?: boolean }).__pwned).toBeUndefined();
});

test("an unknown case reference shows the single 'could not find' message", async () => {
  renderApp("/reviewer/case/LM-0000-NOPE");
  expect(await screen.findByRole("alert")).toHaveTextContent("We could not find that case.");
});


test("explanations from the options agent are shown labelled, and a replaced one is marked as a standard sentence", async () => {
  const base = detail("LM-2026-00001");
  putCase({ ...base, draft: { ...base.draft!, detail: { eligible_options: ["FLEX_MOD"], explanations: [
    { option: "FLEX_MOD", outcome: "PASS", rule_ids: ["FNMA-MOD-001"], summary: "FLEX_MOD passed FNMA-MOD-001.", source: "AGENT" },
    { option: "REPAYMENT_PLAN", outcome: "FAIL", rule_ids: ["FNMA-RPP-002"], summary: "REPAYMENT_PLAN is not eligible under FNMA-RPP-002 (rule set 2026.01).", source: "TEMPLATE" }] } } });
  renderApp("/reviewer/case/LM-2026-00001");
  expect(await screen.findByRole("heading", { name: "Why each option passed or failed" })).toBeInTheDocument();
  expect(screen.getByText(/each checked against the rules engine/)).toBeInTheDocument();
  expect(screen.getByText("agent explanation, checked")).toBeInTheDocument();
  expect(screen.getByText("standard sentence")).toBeInTheDocument();
  expect(screen.getByText(/Rules: FNMA-RPP-002/)).toBeInTheDocument();
});

test("a draft with no explanations shows no such section", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  renderApp("/reviewer/case/LM-2026-00001");
  await screen.findByRole("heading", { name: "Recommendation" });
  expect(screen.queryByRole("heading", { name: "Why each option passed or failed" })).not.toBeInTheDocument();
});
