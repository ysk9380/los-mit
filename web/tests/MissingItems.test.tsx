import { screen, within } from "@testing-library/react";
import { CLEAN_LOAN, CLEAN_REF, state } from "../src/mocks/fixtures";
import { renderApp } from "./helpers";

const ALL = ["FORM_710_UBAF", "HARDSHIP_LETTER", "BANK_STATEMENT_M1", "BANK_STATEMENT_M2", "IRS_4506C", "PAYSTUB_1", "PAYSTUB_2"];
const seed = (over: Partial<{ attached: string[]; stale: string[]; unreadable: string[] }>) => {
  state.cases[CLEAN_REF] = { loan: CLEAN_LOAN, attached: ALL, ...over };
  sessionStorage.setItem("loan", CLEAN_LOAN);
};

test("a case missing a document says 'We need more from you' and names the item in plain words", async () => {
  seed({ attached: ALL.filter((t) => t !== "BANK_STATEMENT_M2") });
  renderApp(`/borrower/case/${CLEAN_REF}`);
  expect(await screen.findByText("We need more from you")).toBeInTheDocument();
  expect(screen.getByText("We have not received your Bank statement m2.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Attach sample document for Bank statement m2" })).toBeInTheDocument();
});

test("attaching the only missing item removes the request and shows 'Under review'", async () => {
  seed({ attached: ALL.filter((t) => t !== "BANK_STATEMENT_M2") });
  const { user } = renderApp(`/borrower/case/${CLEAN_REF}`);
  await user.click(await screen.findByRole("button", { name: /Attach sample document for Bank statement m2/ }));
  expect(await screen.findByText("Under review")).toBeInTheDocument();
  expect(screen.queryByText(/We have not received/)).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Attach sample document/ })).not.toBeInTheDocument();
});

test("with two items outstanding only the attached one's request disappears", async () => {
  seed({ attached: ALL.filter((t) => !["BANK_STATEMENT_M2", "IRS_4506C"].includes(t)) });
  const { user } = renderApp(`/borrower/case/${CLEAN_REF}`);
  await user.click(await screen.findByRole("button", { name: /Attach sample document for Irs 4506c/ }));
  expect(await screen.findByText(/Bank statement m2/)).toBeInTheDocument();
  expect(screen.queryByText(/Irs 4506c/)).not.toBeInTheDocument();
  expect(screen.getByText("We need more from you")).toBeInTheDocument();
});

test("stale and unreadable documents are asked for in plain words with the reason", async () => {
  seed({ stale: ["PAYSTUB_1"], unreadable: ["PAYSTUB_2"] });
  renderApp(`/borrower/case/${CLEAN_REF}`);
  const list = await screen.findByRole("list");
  expect(within(list).getByText("Your Paystub 1 is too old. Please send a newer one.")).toBeInTheDocument();
  expect(within(list).getByText("We could not read your Paystub 2. Please send a clearer copy.")).toBeInTheDocument();
});

test("a case that is under review or decided offers no attach buttons and says it is closed to changes", async () => {
  seed({});
  renderApp(`/borrower/case/${CLEAN_REF}`);
  expect(await screen.findByText("Under review")).toBeInTheDocument();
  expect(screen.getByText(/closed to changes/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Attach/ })).not.toBeInTheDocument();
});

test("a refusal from the system is shown as its own message", async () => {
  seed({ attached: ALL.filter((t) => t !== "BANK_STATEMENT_M2") });
  const { user } = renderApp(`/borrower/case/${CLEAN_REF}`);
  const button = await screen.findByRole("button", { name: /Attach sample document for Bank statement m2/ });
  state.decided.add(CLEAN_REF);   // the case moves on before the click arrives
  await user.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent(/closed to changes/);
});
