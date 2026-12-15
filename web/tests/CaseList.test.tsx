import { screen, within } from "@testing-library/react";
import { detail, putCase, scenarios } from "../src/mocks/reviewer-fixtures";
import { renderApp } from "./helpers";

test("an empty system says there are no cases", async () => {
  renderApp("/reviewer");
  expect(await screen.findByText("There are no cases yet.")).toBeInTheDocument();
});

test("rows show reference, status, outcome, age and a 'waits on you' marker, in the order the API gives", async () => {
  putCase(detail("LM-2026-00300", { status: "FINAL", final_outcome: "OPTION:FLEX_MOD", reviews: [] }));
  putCase(scenarios.recommended("LM-2026-00001"));
  putCase(scenarios.denial("LM-2026-00067"));
  renderApp("/reviewer");
  const rows = (await screen.findAllByRole("row")).slice(1);
  expect(rows).toHaveLength(3);
  // the mock API, like the real one, lists cases waiting on a person first
  expect(within(rows[0]).getByRole("link", { name: "LM-2026-00001" })).toBeInTheDocument();
  expect(within(rows[0]).getByText("Awaiting review")).toBeInTheDocument();
  expect(within(rows[0]).getByText("Recommended")).toBeInTheDocument();
  expect(within(rows[0]).getByText(/Waits on you \(first review\)/)).toBeInTheDocument();
  expect(within(rows[0]).getAllByRole("cell")[3]).toHaveTextContent(/^(just now|\d+ (min|h|d))$/);
  expect(within(rows[1]).getByText("No retention option")).toBeInTheDocument();
  expect(within(rows[2]).getByRole("link", { name: "LM-2026-00300" })).toBeInTheDocument();
  expect(within(rows[2]).getByText("Final")).toBeInTheDocument();
  expect(within(rows[2]).getByText("Flex mod")).toBeInTheDocument();
  expect(within(rows[2]).queryByText(/Waits on you/)).not.toBeInTheDocument();
});

test("the open-flag count is shown for each case", async () => {
  putCase(scenarios.injection_flag("LM-2026-00011"));
  putCase(scenarios.recommended("LM-2026-00001"));
  renderApp("/reviewer");
  const rows = (await screen.findAllByRole("row")).slice(1);
  const byCase = Object.fromEntries(rows.map((r) => [within(r).getByRole("link", { name: /^LM-/ }).textContent, within(r).getAllByRole("cell").at(-1)?.textContent]));
  expect(byCase).toEqual({ "LM-2026-00011": "1", "LM-2026-00001": "0" });
});

test("Refresh fetches again and shows a case that arrived since", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = renderApp("/reviewer");
  await screen.findByRole("link", { name: "LM-2026-00001" });
  putCase(scenarios.recommended("LM-2026-00002"));
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  expect(await screen.findByRole("link", { name: "LM-2026-00002" })).toBeInTheDocument();
});

test("the typed reviewer name is kept for the session and the page says it is not authenticated", async () => {
  const { user } = renderApp("/reviewer");
  await user.type(screen.getByLabelText(/Your name/), "Dana Reviewer");
  expect(sessionStorage.getItem("reviewer")).toBe("Dana Reviewer");
  expect(screen.getByLabelText(/not authenticated/)).toBeInTheDocument();
});

test("each row links to the loan information in a new tab", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  renderApp("/reviewer");
  const link = await screen.findByRole("link", { name: "Loan information for LM-2026-00001 (opens in a new tab)" });
  expect(link).toHaveAttribute("href", "/reviewer/loan/LM-2026-00001");
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
});
