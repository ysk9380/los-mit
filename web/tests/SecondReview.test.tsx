import { screen, within } from "@testing-library/react";
import { putCase, rv, scenarios } from "../src/mocks/reviewer-fixtures";
import { renderApp } from "./helpers";

const ID = "LM-2026-00067";
async function openDenial() {
  putCase(scenarios.denial(ID));
  const r = renderApp(`/reviewer/case/${ID}`);
  await screen.findByRole("heading", { name: "Decision" });
  return r;
}
type U = ReturnType<typeof renderApp>["user"];
async function act(user: U, name: string, reason: string, button: RegExp) {
  const n = screen.getByLabelText("Your name"); await user.clear(n); await user.type(n, name);
  const r = screen.getByLabelText("Reason"); await user.clear(r); await user.type(r, reason);
  await user.click(screen.getByRole("button", { name: button }));
}

test("accepting a no-option draft sends it to second review and it is not final", async () => {
  const { user } = await openDenial();
  await act(user, "Alice", "No retention option.", /Accept the denial recommendation/);
  expect(await screen.findByRole("heading", { name: "Second review" })).toBeInTheDocument();
  expect(screen.getByText("Awaiting second review")).toBeInTheDocument();
  expect(screen.queryByText(/Final outcome/)).not.toBeInTheDocument();
  expect(rv.cases[ID].status).toBe("AWAITING_SECOND_REVIEW");
});

test("rejecting a recommendation also needs a second reviewer", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = renderApp("/reviewer/case/LM-2026-00001");
  await screen.findByRole("heading", { name: "Decision" });
  await act(user, "Alice", "Not suitable.", /^Reject/);
  expect(await screen.findByRole("heading", { name: "Second review" })).toBeInTheDocument();
  expect(rv.cases["LM-2026-00001"].final_outcome).toBeNull();
});

test("the second reviewer sees the first reviewer's name, decision and reason and can only agree or disagree", async () => {
  const { user } = await openDenial();
  await act(user, "Alice", "No retention option.", /Accept the denial recommendation/);
  const panel = (await screen.findByRole("heading", { name: "Second review" })).parentElement!;
  expect(panel).toHaveTextContent("First reviewer: Alice");
  expect(panel).toHaveTextContent("Accept");
  expect(panel).toHaveTextContent("No retention option.");
  expect(within(panel).getByRole("button", { name: "Agree with the first reviewer" })).toBeInTheDocument();
  expect(within(panel).getByRole("button", { name: "Disagree" })).toBeInTheDocument();
  expect(within(panel).queryByRole("button", { name: /Approve|Accept the denial|Reject the request|Edit/ })).not.toBeInTheDocument();
});

test("the same person, in any capitalisation or spacing, is refused with the system's message and the case stays open", async () => {
  const { user } = await openDenial();
  await act(user, "Alice", "No retention option.", /Accept the denial recommendation/);
  await screen.findByRole("heading", { name: "Second review" });
  for (const same of ["Alice", " alice ", "ALICE"]) {
    await act(user, same, "I agree.", /Agree with the first reviewer/);
    expect(await screen.findByRole("alert")).toHaveTextContent("the second reviewer must be a different person");
  }
  expect(rv.cases[ID].status).toBe("AWAITING_SECOND_REVIEW");
  expect(rv.cases[ID].reviews).toHaveLength(1);
});

test("a different person agreeing makes it final as a denial, showing both names and reasons", async () => {
  const { user } = await openDenial();
  await act(user, "Alice", "No retention option.", /Accept the denial recommendation/);
  await screen.findByRole("heading", { name: "Second review" });
  await act(user, "Bob", "I checked the rules.", /Agree with the first reviewer/);
  expect(await screen.findByText(/Final outcome:/)).toHaveTextContent("Denied");
  const history = screen.getByRole("heading", { name: "Review history" }).parentElement!;
  for (const t of ["Alice", "Bob", "No retention option.", "I checked the rules.", "First review", "Second review"]) expect(history).toHaveTextContent(t);
  expect(screen.getByText(/This case is final/)).toBeInTheDocument();
});

test("disagreeing returns the case to first review with both opinions kept", async () => {
  const { user } = await openDenial();
  await act(user, "Alice", "No retention option.", /Accept the denial recommendation/);
  await screen.findByRole("heading", { name: "Second review" });
  await act(user, "Bob", "I disagree.", /^Disagree$/);
  expect(await screen.findByRole("heading", { name: "Decision" })).toBeInTheDocument();
  expect(screen.getByText("Awaiting review")).toBeInTheDocument();
  const history = screen.getByRole("heading", { name: "Review history" }).parentElement!;
  expect(history).toHaveTextContent("Alice");
  expect(history).toHaveTextContent("I disagree.");
  expect(rv.cases[ID].round).toBe(2);
});

test("no control completes a denial with one reviewer", async () => {
  const { user } = await openDenial();
  await act(user, "Alice", "No retention option.", /Accept the denial recommendation/);
  await screen.findByRole("heading", { name: "Second review" });
  expect(screen.queryByText(/Final outcome/)).not.toBeInTheDocument();
  expect(rv.cases[ID].final_outcome).toBeNull();
  expect(screen.queryByRole("button", { name: /Approve|Accept the denial|Record referral/ })).not.toBeInTheDocument();
});
