import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { CLEAN_LOAN, LOOKUP } from "../src/mocks/fixtures";
import { renderApp } from "./helpers";

async function openForm(user: ReturnType<typeof renderApp>["user"]) {
  await user.type(screen.getByLabelText("Loan number"), CLEAN_LOAN);
  await user.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByRole("heading", { name: "Hardship request" });
}

const fill = async (user: ReturnType<typeof renderApp>["user"], over: Record<string, string> = {}) => {
  const v = { reason: "REDUCED_INCOME", start: "2026-05-01", income: "9257.76", expenses: "3369.03", ...over };
  await user.selectOptions(screen.getByLabelText("Reason for your hardship"), v.reason);
  fireEvent.change(screen.getByLabelText("Start date"), { target: { value: v.start } });
  await user.clear(screen.getByLabelText("Monthly income before tax")); await user.type(screen.getByLabelText("Monthly income before tax"), v.income);
  await user.clear(screen.getByLabelText("Monthly living expenses")); await user.type(screen.getByLabelText("Monthly living expenses"), v.expenses);
  await user.click(screen.getByLabelText("Yes"));
};

test("every field has a visible label and the form lists one attach row per required document", async () => {
  const { user } = renderApp("/borrower");
  await openForm(user);
  for (const l of ["Reason for your hardship", "Start date", "Monthly income before tax", "Monthly living expenses", "Yes", "No"])
    expect(screen.getByLabelText(l)).toBeInTheDocument();
  const rows = document.querySelectorAll(".attach-row");
  expect(rows).toHaveLength(LOOKUP.required_documents.length);
  expect(screen.getAllByText("Not attached")).toHaveLength(LOOKUP.required_documents.length);
});

test("an empty submit shows a message beside each field, focuses the first, and keeps what was entered", async () => {
  const { user } = renderApp("/borrower");
  await openForm(user);
  await user.type(screen.getByLabelText("Monthly income before tax"), "abc");
  await user.click(screen.getByRole("button", { name: "Submit request" }));
  expect(await screen.findByText("Choose the reason for your hardship.")).toBeInTheDocument();
  expect(screen.getByText("Start date is required.")).toBeInTheDocument();
  expect(screen.getByText("Income is required and must be a number.")).toBeInTheDocument();
  expect(screen.getByText("Expenses is required and must be a number.")).toBeInTheDocument();
  expect(screen.getByText("Say whether you intend to keep the home.")).toBeInTheDocument();
  expect(screen.getByLabelText("Monthly income before tax")).toHaveValue("abc");
  await waitFor(() => expect(screen.getByLabelText("Reason for your hardship")).toHaveFocus());
});

test("a start date after the as-of date and a negative amount are refused with specific wording", async () => {
  const { user } = renderApp("/borrower");
  await openForm(user);
  await fill(user, { start: "2026-10-16", income: "-5" });
  await user.click(screen.getByRole("button", { name: "Submit request" }));
  expect(await screen.findByText("Start date cannot be after 2026-10-15.")).toBeInTheDocument();
  expect(screen.getByText("Income cannot be negative.")).toBeInTheDocument();
  expect(screen.getByLabelText("Monthly living expenses")).toHaveValue("3369.03");
});

test("Attach marks a row and Remove undoes it", async () => {
  const { user } = renderApp("/borrower");
  await openForm(user);
  await user.click(screen.getByRole("button", { name: "Attach sample document for Paystub 1" }));
  expect(screen.getByText("Attached: paystub_1.pdf")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Remove Paystub 1" }));
  expect(screen.queryByText("Attached: paystub_1.pdf")).not.toBeInTheDocument();
});

test("a valid submit with everything attached shows the case reference and 'Under review'", async () => {
  const { user } = renderApp("/borrower");
  await openForm(user);
  await fill(user);
  for (const d of LOOKUP.required_documents) await user.click(screen.getByRole("button", { name: `Attach sample document for ${d.label}` }));
  await user.click(screen.getByRole("button", { name: "Submit request" }));
  expect(await screen.findByText("Under review")).toBeInTheDocument();
  expect(screen.getByText("LM-2026-00001")).toBeInTheDocument();
});

test("an unknown loan number shows the single 'could not find' message", async () => {
  const { user } = renderApp("/borrower");
  await user.type(screen.getByLabelText("Loan number"), "1234");
  await user.click(screen.getByRole("button", { name: "Continue" }));
  const message = await screen.findByText("We could not find that loan. Check the number and try again.");
  expect(within(screen.getByRole("alert")).getByText(message.textContent!)).toBeInTheDocument();
});

test("a loan number with letters is refused before any request", async () => {
  const { user } = renderApp("/borrower");
  await user.type(screen.getByLabelText("Loan number"), "12ab");
  await user.click(screen.getByRole("button", { name: "Continue" }));
  expect(await screen.findByText("Enter your loan number using digits only.")).toBeInTheDocument();
});
