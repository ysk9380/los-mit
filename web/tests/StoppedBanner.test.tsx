import { screen } from "@testing-library/react";
import { agentRun, agentScenarios, detail, putCase, rv } from "../src/mocks/reviewer-fixtures";
import { renderApp } from "./helpers";

const open = async (id: string) => { renderApp(`/reviewer/case/${id}`); return screen.findByRole("heading", { name: "An agent stopped" }); };

test("a stopped case shows the agent, the reason, no decision controls and a re-run button", async () => {
  putCase(agentScenarios.stopped("LM-2026-00002"));
  await open("LM-2026-00002");
  expect(screen.getByText(/could not finish: the model could not be reached/)).toBeInTheDocument();
  expect(screen.getByText(/no decision can be recorded until it has run/)).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Decision" })).toBeNull();
  expect(screen.queryByRole("button", { name: /^Approve|Accept|Reject/ })).toBeNull();
  expect(screen.getByRole("button", { name: "Re-run this step" })).toBeInTheDocument();
});

test("pressing re-run calls the API and the case moves on to review", async () => {
  putCase(agentScenarios.stopped("LM-2026-00003"));
  const { user } = renderApp("/reviewer/case/LM-2026-00003");
  await screen.findByRole("heading", { name: "An agent stopped" });
  await user.click(screen.getByRole("button", { name: "Re-run this step" }));
  await screen.findByRole("heading", { name: "Decision" }) .catch(() => null);
  expect(screen.queryByRole("heading", { name: "An agent stopped" })).toBeNull();
  expect(rv.cases["LM-2026-00003"].status).toBe("AWAITING_REVIEW");
});

test("a case that is not stopped has no banner", async () => {
  putCase(detail("LM-2026-00004"));
  renderApp("/reviewer/case/LM-2026-00004");
  await screen.findByRole("heading", { name: "Agent activity" });
  expect(screen.queryByRole("heading", { name: "An agent stopped" })).toBeNull();
  void agentRun;
});

test("the activity of a stopped attempt says the case is waiting, not that a standard path supplied the result", async () => {
  putCase(agentScenarios.stopped("LM-2026-00005"));
  await open("LM-2026-00005");
  expect(screen.getByText("The model was not available. The case is waiting for a re-run.")).toBeInTheDocument();
  expect(screen.queryByText(/standard checks supplied the result/)).toBeNull();
});

test("accepted and rejected claims of a new-style run are rows in one table", async () => {
  putCase(detail("LM-2026-00006", { agent_runs: [agentRun({ reconciliation: { accepted: [{ category: "missing", item: "A_DOC" }],
    rejected: [{ reason: "stale: B_DOC is not in the tool result" }] } })] }));
  renderApp("/reviewer/case/LM-2026-00006");
  await screen.findByRole("heading", { name: "Agent activity" });
  expect(screen.getByText("Accepted: supported by the tool results")).toBeInTheDocument();
  expect(screen.getByText("Missing: A_DOC")).toBeInTheDocument();
  expect(screen.getByText("stale: B_DOC is not in the tool result")).toBeInTheDocument();
});
