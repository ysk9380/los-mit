import { expect, test } from "@playwright/test";

// Mock mode, in a real browser: MSW answers /api in the page, so the screens run with no backend at all.
test("mock mode serves the borrower and reviewer screens without the backend", async ({ page }) => {
  await page.goto("/borrower");
  await page.getByLabel("Loan number", { exact: true }).fill("3153581317");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Hardship request" })).toBeVisible();
  await page.getByLabel("Reason for your hardship").selectOption("REDUCED_INCOME");
  await page.getByLabel("Start date").fill("2026-05-01");
  await page.getByLabel("Monthly income before tax").fill("9000");
  await page.getByLabel("Monthly living expenses").fill("3000");
  await page.getByLabel("Yes").check();
  const attach = page.getByRole("button", { name: /^Attach sample document for / });
  for (const label of await attach.evaluateAll((els) => els.map((e) => e.getAttribute("aria-label")!))) await page.getByRole("button", { name: label }).click();
  await page.getByRole("button", { name: "Submit request" }).click();
  await expect(page.getByText("Under review")).toBeVisible();

  await page.goto("/reviewer");
  await page.getByRole("link", { name: "LM-2026-00011" }).click();
  await expect(page.getByText(/treated as data and ignored/)).toBeVisible();
});
