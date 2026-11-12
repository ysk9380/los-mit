import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { CLEAN_LOAN, CLEAN_REF, OTHER_LOAN, state } from "../src/mocks/fixtures";
import { renderApp } from "./helpers";

const ALL = ["FORM_710_UBAF", "HARDSHIP_LETTER", "BANK_STATEMENT_M1", "BANK_STATEMENT_M2", "IRS_4506C", "PAYSTUB_1", "PAYSTUB_2"];
const seed = () => { state.cases[CLEAN_REF] = { loan: CLEAN_LOAN, attached: [...ALL] }; sessionStorage.setItem("loan", CLEAN_LOAN); };
afterEach(() => { vi.useRealTimers(); });

test("shows the status and plain message and nothing a reviewer should see", async () => {
  seed();
  renderApp(`/borrower/case/${CLEAN_REF}`);
  expect(await screen.findByText("Under review")).toBeInTheDocument();
  const text = document.body.textContent ?? "";
  for (const word of [/rule/i, /checker/i, /flag/i, /recommend/i, /\bdraft\b/i, /figure/i, /FNMA|FHA-/]) expect(text).not.toMatch(word);
});

test("Refresh fetches again and shows a changed status", async () => {
  seed();
  const { user } = renderApp(`/borrower/case/${CLEAN_REF}`);
  await screen.findByText("Under review");
  state.decided.add(CLEAN_REF);
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  expect(await screen.findByText("Decision made")).toBeInTheDocument();
});

test("it polls every 5 seconds and stops once a decision has been made", async () => {
  seed();
  vi.useFakeTimers({ shouldAdvanceTime: true });
  renderApp(`/borrower/case/${CLEAN_REF}`);
  await screen.findByText("Under review");
  const first = state.fetches;
  await act(async () => { await vi.advanceTimersByTimeAsync(5100); });
  await waitFor(() => expect(state.fetches).toBeGreaterThan(first));
  state.decided.add(CLEAN_REF);
  await act(async () => { await vi.advanceTimersByTimeAsync(5100); });
  await screen.findByText("Decision made");
  const settled = state.fetches;
  await act(async () => { await vi.advanceTimersByTimeAsync(20000); });
  expect(state.fetches).toBe(settled);
});

test("returning with the reference and loan number shows the same status", async () => {
  seed(); sessionStorage.clear();
  const { user } = renderApp("/borrower");
  await user.type(screen.getByLabelText("Case reference"), CLEAN_REF);
  await user.type(screen.getByLabelText("Loan number for your existing case"), CLEAN_LOAN);
  await user.click(screen.getByRole("button", { name: "View status" }));
  expect(await screen.findByText("Under review")).toBeInTheDocument();
});

test("a wrong loan number gets the same 'could not find' message as an unknown case", async () => {
  seed(); sessionStorage.setItem("loan", OTHER_LOAN);
  renderApp(`/borrower/case/${CLEAN_REF}`);
  expect(await screen.findByText(/We could not find that case/)).toBeInTheDocument();
  expect(screen.queryByText("Under review")).not.toBeInTheDocument();
});

test("without a remembered loan number it asks for one first", async () => {
  state.cases[CLEAN_REF] = { loan: CLEAN_LOAN, attached: [...ALL] };
  const { user } = renderApp(`/borrower/case/${CLEAN_REF}`);
  fireEvent.change(await screen.findByLabelText(/Enter your loan number/), { target: { value: CLEAN_LOAN } });
  await user.click(screen.getByRole("button", { name: "View status" }));
  expect(await screen.findByText("Under review")).toBeInTheDocument();
});
