import { expect, test } from "@playwright/test";
import { CASES } from "./cases";
import { borrowerSubmits, decide, submitViaApi } from "./helpers/flows";
import { watchNetwork } from "./helpers/network";

const BASE = "http://127.0.0.1:5173";
const REVIEWER_DATA = /FHA-|FNMA-|FHLMC-|REGX|unverified|checker|recommend|DRAFT/i;

test("the demo path: submit, pause for a missing document, upload, reviewer decides", async ({ page, request }) => {
  const net = watchNetwork(page, BASE);

  // 1. a borrower submits a clean case and sees it is under review
  await borrowerSubmits(page, CASES.approve.loan);
  await expect(page.getByText("Under review")).toBeVisible();
  await expect(page.getByText(CASES.approve.ref)).toBeVisible();

  // 2. a borrower submits with one document left out and is asked for it by name
  await borrowerSubmits(page, CASES.missing.loan, ["Bank Statement M2"]);
  await expect(page.getByText("We need more from you")).toBeVisible();
  await expect(page.getByText("We have not received your Bank Statement M2.")).toBeVisible();
  // 3. the borrower attaches it to the same case and it moves on
  await page.getByRole("button", { name: "Attach sample document for Bank Statement M2" }).click();
  await expect(page.getByText("Under review")).toBeVisible();
  await expect(page.getByText(/We have not received/)).toHaveCount(0);
  // nothing a reviewer sees ever reached the borrower's pages
  expect(await page.locator("main").innerText()).not.toMatch(REVIEWER_DATA);
  net.assertNoReviewerCalls();

  // two more cases for the edit and reject steps (set up through the API; the same flow as above)
  await submitViaApi(request, CASES.edit.loan);
  await submitViaApi(request, CASES.reject.loan);

  // 4. the reviewer sees the cases waiting
  await page.goto("/reviewer");
  for (const c of [CASES.approve, CASES.missing, CASES.edit, CASES.reject]) await expect(page.getByRole("link", { name: c.ref })).toBeVisible();
  await expect(page.getByText(/Waits on you/).first()).toBeVisible();

  // 5. approve: the recommendation, its rule IDs and versions, its pages, the checker and the draft letters are all on screen
  await page.getByRole("link", { name: CASES.approve.ref }).click();
  await expect(page.getByRole("heading", { name: "Recommendation" })).toBeVisible();
  await expect(page.getByText(/Recommended option:/)).toBeVisible();
  await expect(page.getByRole("cell", { name: /^FHA-ELIG-\d+$/ }).first()).toBeVisible();
  await expect(page.getByRole("cell", { name: "2025.12" }).first()).toBeVisible();
  await expect(page.getByText("unverified").first()).toBeVisible();
  await expect(page.getByText(/Paystub 1, page p1/)).toBeVisible();
  await expect(page.getByText("Checker agrees")).toBeVisible();
  await expect(page.getByText("DRAFT, not sent").first()).toBeVisible();
  await expect(page.getByRole("button", { name: /send/i })).toHaveCount(0);
  await decide(page, "Dana Reviewer", "Figures match the record.", /^Approve$/);
  await expect(page.getByRole("status")).toContainText("Recorded: Accept by Dana Reviewer");
  await expect(page.getByText(/Final outcome:/)).toBeVisible();
  await expect(page.getByText("This case is final")).toBeVisible();

  // 6. edit: change to another option the rules engine found eligible
  await page.goto(`/reviewer/case/${CASES.edit.ref}`);
  const options = await page.getByLabel(/choose a different eligible option/i).locator("option").allTextContents();
  expect(options.length).toBeGreaterThanOrEqual(3);                     // "Choose an option" plus at least two
  const current = (await page.getByText(/Recommended option:/).innerText()).replace("Recommended option: ", "");
  const other = options.slice(1).find((o) => o !== current)!;
  await page.getByLabel(/choose a different eligible option/i).selectOption({ label: other });
  await decide(page, "Dana Reviewer", "A better fit for this borrower.", /Edit: change to the chosen option/);
  await expect(page.getByText(/Final outcome:/)).toContainText(other);

  // 7. reject: a denial of the request, which waits for a second reviewer
  await page.goto(`/reviewer/case/${CASES.reject.ref}`);
  await decide(page, "Dana Reviewer", "Not suitable for a retention option.", /^Reject/);
  await expect(page.getByRole("heading", { name: "Second review" })).toBeVisible();
  await expect(page.getByText("Awaiting second review")).toBeVisible();
  await expect(page.getByText(/Final outcome:/)).toHaveCount(0);

  net.assertOnlyApi();
});
