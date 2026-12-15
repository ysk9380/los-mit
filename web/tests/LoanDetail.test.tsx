import { screen, within } from "@testing-library/react";
import { putCase, scenarios } from "../src/mocks/reviewer-fixtures";
import { fmt } from "../src/reviewer/LoanDetail";
import { renderApp } from "./helpers";

test("the loan page shows the key figures, the payment schedule and the loan record", async () => {
  putCase(scenarios.recommended("LM-2026-00005"));
  renderApp("/reviewer/loan/LM-2026-00005");
  expect(await screen.findByRole("heading", { name: "Loan 5289046483" })).toBeInTheDocument();
  const key = screen.getByText("Unpaid principal balance").closest("dl")!;  // the key figures at the top
  expect(within(key).getByText("$354,689.50")).toBeInTheDocument();
  expect(within(key).getByText("5%")).toBeInTheDocument();
  const pay = screen.getByRole("heading", { name: "Payment schedule and history" }).closest("section")!;
  const rows = within(pay).getAllByRole("row").slice(1);
  expect(rows).toHaveLength(2);
  expect(within(rows[0]).getByText("2026-08-01")).toBeInTheDocument();
  expect(within(rows[0]).getByText("Paid late")).toBeInTheDocument();
  expect(within(rows[1]).getByText("Unpaid")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: /Jamie Bellamy/ })).toBeInTheDocument();
  expect(screen.getByText("364 Willow Bend Way")).toBeInTheDocument();
  expect(screen.getByText("Balances and payment")).toBeInTheDocument();
});

test("an unknown case says so", async () => {
  renderApp("/reviewer/loan/LM-2026-99999");
  expect(await screen.findByRole("alert")).toHaveTextContent("We could not find that case.");
});

test("values are formatted, not recomputed", () => {
  expect(fmt("current_upb", 1234.5)).toBe("$1,234.50");
  expect(fmt("current_interest_rate", 0.0625)).toBe("6.25%");
  expect(fmt("days_past_due", 106)).toBe("106");
  expect(fmt("credit_score", 706)).toBe("706");
  expect(fmt("scra_active_duty", false)).toBe("No");
  expect(fmt("status_at_month_end", "PAID_ON_TIME")).toBe("Paid on time");
  expect(fmt("paid_date", null)).toBe("—");
  expect(fmt("status_at_month_end", "UNPAID")).toBe("Unpaid");
  expect(fmt("state", "MI")).toBe("MI");
  expect(fmt("investor", "FNMA")).toBe("FNMA");
});
