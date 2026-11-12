import { expect, test } from "@playwright/test";
import { CASES } from "./cases";
import { borrowerSubmits, submitViaApi } from "./helpers/flows";

// An automated stand-in for the keyboard and phone-width checks (spec 004 T058). It is not a human pass and not an
// accessibility audit: it checks reachability by Tab, activation by keyboard, visible focus, and horizontal scroll.
test.use({ baseURL: "http://127.0.0.1:5173" });

const noHorizontalScroll = async (page: import("@playwright/test").Page, where: string) => {
  const w = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
  expect(w.scroll, `${where} scrolls sideways at phone width`).toBeLessThanOrEqual(w.client);
};

test("every screen fits a 375 px wide phone with no sideways scroll", async ({ page, request }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto("/"); await noHorizontalScroll(page, "home");
  await page.goto("/borrower"); await noHorizontalScroll(page, "borrower home");
  await borrowerSubmits(page, CASES.phone.loan, ["Bank Statement M2"]);
  await expect(page.getByText("We need more from you")).toBeVisible();
  await noHorizontalScroll(page, "case status");
  await submitViaApi(request, CASES.phoneReviewer.loan);
  await page.goto("/reviewer"); await noHorizontalScroll(page, "case list");
  await page.goto(`/reviewer/case/${CASES.phoneReviewer.ref}`);
  await expect(page.getByRole("heading", { name: "Recommendation" })).toBeVisible();
  await noHorizontalScroll(page, "case detail");
});

test("the intake form can be completed and submitted with the keyboard alone", async ({ page }) => {
  await page.goto("/borrower");
  await page.keyboard.press("Tab"); // skip into the page: the first stops are the navigation links
  await page.getByLabel("Loan number", { exact: true }).focus();
  await page.keyboard.type(CASES.keyboard.loan);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Hardship request" })).toBeVisible();

  const reason = page.getByLabel("Reason for your hardship");
  await reason.focus();
  await reason.selectOption("REDUCED_INCOME");                          // a native select: the browser handles its own keys
  await page.getByLabel("Start date").fill("2026-05-01");               // a native date control has several keyboard stops of its own
  await page.getByLabel("Monthly income before tax").focus();
  await page.keyboard.type("9000");
  await page.keyboard.press("Tab");
  await page.keyboard.type("3000");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Space");                                  // the "Yes" radio

  // Tab reaches every attach button, in order, and each shows a visible focus ring
  const attach = page.getByRole("button", { name: /^Attach sample document for / });
  const count = await attach.count();
  expect(count).toBeGreaterThanOrEqual(5);
  for (let i = 0; i < count; i++) {
    await page.keyboard.press("Tab");
    const focused = page.locator(":focus");
    await expect(focused).toHaveAttribute("aria-label", /^Attach sample document for /);
    const outline = await focused.evaluate((e) => getComputedStyle(e).outlineStyle);
    expect(outline).not.toBe("none");
    await page.keyboard.press("Enter");
  }
  await page.keyboard.press("Tab");
  await expect(page.locator(":focus")).toHaveText("Submit request");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Under review")).toBeVisible();
});

test("a reviewer can decide with the keyboard alone and focus lands on the result", async ({ page, request }) => {
  await submitViaApi(request, CASES.keyboardReviewer.loan);
  await page.goto(`/reviewer/case/${CASES.keyboardReviewer.ref}`);
  await page.getByLabel("Your name", { exact: true }).focus();
  await page.keyboard.type("Keyboard Reviewer");
  await page.keyboard.press("Tab");
  await page.keyboard.type("Reviewed with the keyboard.");
  await page.keyboard.press("Tab");                                    // the edit option select
  await page.keyboard.press("Tab");                                    // Approve
  await expect(page.locator(":focus")).toHaveText("Approve");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toContainText("Recorded: Accept by Keyboard Reviewer");
  await expect(page.getByRole("status")).toBeFocused();
});
