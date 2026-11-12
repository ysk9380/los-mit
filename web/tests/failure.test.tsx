import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { Component, type ReactNode } from "react";
import { render } from "@testing-library/react";
import { ErrorBoundary } from "../src/ErrorNotice";
import { CLEAN_LOAN, CLEAN_REF, state } from "../src/mocks/fixtures";
import { putCase, scenarios } from "../src/mocks/reviewer-fixtures";
import { server } from "../src/mocks/server";
import { renderApp } from "./helpers";
import { fireEvent } from "@testing-library/react";

const ALL = ["FORM_710_UBAF", "HARDSHIP_LETTER", "BANK_STATEMENT_M1", "BANK_STATEMENT_M2", "IRS_4506C", "PAYSTUB_1", "PAYSTUB_2"];
const NO_TRACE = /TypeError|Error:|stack|at \w+\.|node_modules|undefined|\[object/;

async function fillAndSubmit(user: ReturnType<typeof renderApp>["user"]) {
  await user.type(screen.getByLabelText("Loan number"), CLEAN_LOAN);
  await user.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByRole("heading", { name: "Hardship request" });
  await user.selectOptions(screen.getByLabelText("Reason for your hardship"), "REDUCED_INCOME");
  fireEvent.change(screen.getByLabelText("Start date"), { target: { value: "2026-05-01" } });
  await user.type(screen.getByLabelText("Monthly income before tax"), "9000");
  await user.type(screen.getByLabelText("Monthly living expenses"), "3000");
  await user.click(screen.getByLabelText("Yes"));
  await user.click(screen.getByRole("button", { name: "Submit request" }));
}

test.each([
  ["the network is down", () => HttpResponse.error()],
  ["the system answers 500 with no useful body", () => new HttpResponse("Internal Server Error", { status: 500 })],
])("when %s the form says so clearly and keeps everything the borrower entered", async (_n, resolver) => {
  server.use(http.post("/api/borrower/cases", resolver));
  const { user } = renderApp("/borrower");
  await fillAndSubmit(user);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toMatch(/could not reach the system|went wrong on our side/i);
  expect(alert.textContent).not.toMatch(NO_TRACE);
  expect(screen.getByLabelText("Monthly income before tax")).toHaveValue("9000");
  expect(screen.getByLabelText("Reason for your hardship")).toHaveValue("REDUCED_INCOME");
  expect(screen.getByRole("button", { name: "Submit request" })).toBeEnabled();     // the borrower can try again
});

test("the status page keeps the last good status and says the system could not be reached", async () => {
  state.cases[CLEAN_REF] = { loan: CLEAN_LOAN, attached: ALL }; sessionStorage.setItem("loan", CLEAN_LOAN);
  const { user } = renderApp(`/borrower/case/${CLEAN_REF}`);
  await screen.findByText("Under review");
  server.use(http.get("/api/borrower/cases/:ref", () => HttpResponse.error()));
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  expect((await screen.findByRole("alert")).textContent).toMatch(/could not reach the system/i);
  expect(screen.getByText("Under review")).toBeInTheDocument();
});

test("the case list keeps the last good list and shows a plain message", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = renderApp("/reviewer");
  await screen.findByRole("link", { name: "LM-2026-00001" });
  server.use(http.get("/api/cases", () => new HttpResponse("boom", { status: 500 })));
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).not.toMatch(NO_TRACE);
  expect(screen.getByRole("link", { name: "LM-2026-00001" })).toBeInTheDocument();
});

test("a failed decision keeps what the reviewer typed", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = renderApp("/reviewer/case/LM-2026-00001");
  await screen.findByRole("heading", { name: "Decision" });
  server.use(http.post("/api/cases/:id/decision", () => HttpResponse.error()));
  await user.type(screen.getByLabelText("Your name"), "Dana");
  await user.type(screen.getByLabelText("Reason"), "Looks right.");
  await user.click(screen.getByRole("button", { name: /^Approve$/ }));
  expect((await screen.findByRole("alert")).textContent).toMatch(/could not reach the system/i);
  expect(screen.getByLabelText("Reason")).toHaveValue("Looks right.");
  expect(screen.getByLabelText("Your name")).toHaveValue("Dana");
});

test("a rendering failure shows a plain message and no error text", () => {
  class Boom extends Component<{ children?: ReactNode }> { render(): ReactNode { throw new Error("secret internal detail"); } }
  const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
  render(<ErrorBoundary><Boom /></ErrorBoundary>);
  expect(screen.getByRole("alert")).toHaveTextContent(/Something went wrong on this page/);
  expect(document.body.textContent).not.toMatch(/secret internal detail/);
  spy.mockRestore();
});
