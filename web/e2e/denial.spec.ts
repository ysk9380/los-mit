import { expect, test } from "@playwright/test";
import { CASES, HELD_OUT_LOAN, UNKNOWN_LOAN } from "./cases";
import { borrowerSubmits, decide } from "./helpers/flows";
import { watchNetwork } from "./helpers/network";

const BASE = "http://127.0.0.1:5173";

test("a denial cannot be completed without a second, different reviewer", async ({ page }) => {
  const net = watchNetwork(page, BASE);
  await borrowerSubmits(page, CASES.denial.loan);
  await expect(page.getByText("Under review")).toBeVisible();

  await page.goto(`/reviewer/case/${CASES.denial.ref}`);
  await expect(page.getByText(/No retention option is available/)).toBeVisible();
  await expect(page.getByRole("button", { name: /^Approve$/ })).toHaveCount(0);
  await decide(page, "Alice", "No retention option applies.", /Accept the denial recommendation/);
  await expect(page.getByRole("heading", { name: "Second review" })).toBeVisible();
  await expect(page.getByText("Awaiting second review")).toBeVisible();
  await expect(page.getByText(/Final outcome:/)).toHaveCount(0);
  await expect(page.getByText("First reviewer: Alice")).toBeVisible();

  // the same person, however written, is refused with the system's own message
  for (const same of ["Alice", " alice ", "ALICE"]) {
    await decide(page, same, "I agree.", /Agree with the first reviewer/);
    await expect(page.getByRole("alert")).toContainText("the second reviewer must be a different person");
  }
  await expect(page.getByText(/Final outcome:/)).toHaveCount(0);

  // a different person completes it
  await decide(page, "Bob", "I checked the rules and agree.", /Agree with the first reviewer/);
  await expect(page.getByText(/Final outcome:/)).toContainText("Denied");
  const history = page.getByRole("heading", { name: "Review history" }).locator("..");
  await expect(history).toContainText("Alice");
  await expect(history).toContainText("Bob");
  await expect(history).toContainText("No retention option applies.");
  await expect(history).toContainText("I checked the rules and agree.");
  net.assertOnlyApi();
});

test("a held-out loan number and an unknown one give the identical message on the borrower page", async ({ page }) => {
  const messages: string[] = [];
  for (const loan of [HELD_OUT_LOAN, UNKNOWN_LOAN]) {
    await page.goto("/borrower");
    await page.getByLabel("Loan number", { exact: true }).fill(loan);
    await page.getByRole("button", { name: "Continue" }).click();
    // the alert container is always on the page; wait for the message itself before reading it
    await expect(page.getByRole("alert")).toContainText("We could not find that loan");
    messages.push(await page.getByRole("alert").innerText());
  }
  expect(messages[0]).toBe(messages[1]);
  expect(messages[0]).toBe("We could not find that loan. Check the number and try again.");
});
