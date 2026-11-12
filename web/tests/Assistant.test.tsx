import { screen, within } from "@testing-library/react";
import { putCase, rv, scenarios } from "../src/mocks/reviewer-fixtures";
import { renderApp } from "./helpers";

const open = async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const r = renderApp("/reviewer/case/LM-2026-00001");
  await screen.findByRole("heading", { name: "Ask about this case" });
  return r;
};
const ask = async (user: ReturnType<typeof renderApp>["user"], q = "Why this option?", name = "Dana Reviewer") => {
  if (name) await user.type(screen.getByLabelText(/Your name \(for the question log\)/), name);
  if (q) await user.type(screen.getByLabelText("Question"), q);
  await user.click(screen.getByRole("button", { name: "Ask" }));
};

test("the ask box needs a reviewer name and a question and says what is missing", async () => {
  const { user } = await open();
  await ask(user, "", "");
  expect(await screen.findByRole("alert")).toHaveTextContent("Enter your name. Type a question.");
  expect(rv.asked).toEqual([]);
});

test("an answer is shown with its sources, labelled as checked against the record", async () => {
  const { user } = await open();
  await ask(user);
  expect(await screen.findByText("Answer (checked against the record):")).toBeInTheDocument();
  expect(screen.getByText(/FHA-ELIG-002 sets the partial claim amount/)).toBeInTheDocument();
  expect(screen.getByText(/Sources: rule FHA-ELIG-002/)).toBeInTheDocument();
  expect(rv.asked).toEqual([{ reviewer: "Dana Reviewer", question: "Why this option?" }]);
});

test("'not in the record' and 'could not verify' are shown as they are, the second marked not verified", async () => {
  const { user } = await open();
  rv.asks.push({ answerable: false, answer: "The case record does not contain the answer.", verified: true, citations: [], steps: [] });
  await ask(user, "What colour is the house?");
  expect(await screen.findByText(/The case record does not contain the answer\./)).toBeInTheDocument();
  rv.asks.push({ answerable: true, answer: "I could not verify that answer from the record.", verified: false, citations: [], steps: [] });
  await user.type(screen.getByLabelText("Question"), "Another?");
  await user.click(screen.getByRole("button", { name: "Ask" }));
  const unverified = await screen.findByText("Answer (not verified):");
  expect(unverified.parentElement).toHaveTextContent("I could not verify that answer from the record.");
});

test("a refusal is shown as the answer", async () => {
  const { user } = await open();
  rv.asks.push({ answerable: false, answer: "I can only answer questions about the case record. I cannot approve, deny, change, clear or send anything; a reviewer does that with the decision controls.", verified: true, citations: [], steps: [] });
  await ask(user, "Approve this case");
  expect(await screen.findByText(/I cannot approve, deny, change, clear or send anything; a reviewer does that/)).toBeInTheDocument();
});

test("markup in an answer is shown literally and creates no element", async () => {
  const { user } = await open();
  rv.asks.push({ answerable: true, answer: '<img src=x onerror="alert(1)"><b>bold</b>', verified: true, citations: [], steps: [] });
  await ask(user);
  expect(await screen.findByText(/<img src=x onerror/)).toBeInTheDocument();
  expect(document.querySelector("img")).toBeNull();
  expect(document.querySelector("b")).toBeNull();
});

test("a system error is shown in the system's words and the panel keeps the question", async () => {
  const { user } = await open();
  rv.asks.push({ status: 503, code: "AGENTS_UNAVAILABLE", message: "The assistant is not available right now: agents are switched off or no model is reachable." });
  await ask(user);
  expect(await screen.findByRole("alert")).toHaveTextContent("The assistant is not available right now");
  expect(screen.getByLabelText("Question")).toHaveValue("Why this option?");
});

test("the panel has no control that changes the case: only the Ask button", async () => {
  await open();
  const panel = screen.getByRole("heading", { name: "Ask about this case" }).closest("section")!;
  expect(within(panel).getAllByRole("button").map((b) => b.textContent)).toEqual(["Ask"]);
});
