import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const STATEMENT = { hardship_reason: "REDUCED_INCOME", hardship_start_date: "2026-05-01", monthly_income: 9257.76,
  monthly_expenses: 3369.03, keep_home: true };

/** The borrower fills the form and attaches every document except those named in `leaveOut`, then submits. */
export async function borrowerSubmits(page: Page, loan: string, leaveOut: string[] = []) {
  await page.goto("/borrower");
  await page.getByLabel("Loan number", { exact: true }).fill(loan);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Hardship request" })).toBeVisible();
  await page.getByLabel("Reason for your hardship").selectOption("REDUCED_INCOME");
  await page.getByLabel("Start date").fill("2026-05-01");
  await page.getByLabel("Monthly income before tax").fill("9257.76");
  await page.getByLabel("Monthly living expenses").fill("3369.03");
  await page.getByLabel("Yes").check();
  const attach = page.getByRole("button", { name: /^Attach sample document for / });
  const labels = await attach.evaluateAll((els) => els.map((e) => e.getAttribute("aria-label")!));
  for (const label of labels) {
    if (leaveOut.some((x) => label.includes(x))) continue;
    await page.getByRole("button", { name: label }).click();
  }
  await page.getByRole("button", { name: "Submit request" }).click();
}

/** Open a case through the borrower API (setup only; the UI flows are exercised for the cases that matter). */
export async function submitViaApi(request: APIRequestContext, loan: string) {
  const look = await (await request.post("/api/borrower/lookup", { data: { loan_number: loan } })).json();
  const r = await request.post("/api/borrower/cases", { data: { loan_number: loan, statement: STATEMENT,
    attach: look.required_documents.map((d: { document_type: string }) => d.document_type) } });
  expect(r.status()).toBe(201);
  return r.json();
}

export async function decide(page: Page, name: string, reason: string, button: RegExp) {
  await page.getByLabel("Your name", { exact: true }).fill(name);
  await page.getByLabel("Reason", { exact: true }).fill(reason);
  await page.getByRole("button", { name: button }).click();
}
