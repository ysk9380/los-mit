import { screen, within } from "@testing-library/react";
import { agentRun, agentScenarios, detail, putCase } from "../src/mocks/reviewer-fixtures";
import { renderApp } from "./helpers";

const open = async (id: string) => { renderApp(`/reviewer/case/${id}`); await screen.findByRole("heading", { name: "Agent activity" }); };

test("steps are shown in order with the tool, its result and the rationale labelled as the agent's unverified words", async () => {
  putCase(agentScenarios.confirmed("LM-2026-00002"));
  await open("LM-2026-00002");
  const steps = screen.getAllByRole("listitem").filter((li) => /^Step \d/.test(li.textContent ?? ""));
  expect(steps.map((s) => s.textContent)).toEqual([
    expect.stringContaining("Step 1: check_completeness"), expect.stringContaining("Step 2: scan_instructions"), expect.stringContaining("Step 3: submit_answer")]);
  expect(steps[0]).toHaveTextContent('{"missing":["BANK_STATEMENT_M2"]}');
  expect(steps[0]).toHaveTextContent("The agent's words, unverified: start with what is required");
  expect(screen.getByText(/Document agent \(qwen2.5:7b\)/)).toBeInTheDocument();
  expect(screen.getByText(/Completed in 3 steps/)).toBeInTheDocument();
});

test("each finding says who found it", async () => {
  putCase(agentScenarios.confirmed("LM-2026-00002"));
  await open("LM-2026-00002");
  expect(screen.getByText(/Found by: agent and checks/)).toBeInTheDocument();
  putCase(agentScenarios.forgetful("LM-2026-00003"));
  renderApp("/reviewer/case/LM-2026-00003");
  expect(await screen.findByText(/Found by: checks/)).toBeInTheDocument();
});

test("confirmed, added and discarded claims are each shown plainly", async () => {
  putCase(detail("LM-2026-00004", { agent_runs: [agentRun({ reconciliation: {
    confirmed: [{ category: "missing", item: "A_DOC" }], added: [{ category: "stale", item: "B_DOC", note: "missed by the agent" }],
    discarded: [{ category: "illegible", item: "C_DOC", note: "claimed by the agent, not confirmed by the checks" }] } })] }));
  await open("LM-2026-00004");
  expect(screen.getByText(/Confirmed by the checks: missing A_DOC/)).toBeInTheDocument();
  expect(screen.getByText(/Missed by the agent, added by the checks: stale B_DOC/)).toBeInTheDocument();
  expect(screen.getByText(/Claimed by the agent, not confirmed: illegible C_DOC/)).toBeInTheDocument();
});

test("a refused tool request is shown as refused", async () => {
  putCase(agentScenarios.refused("LM-2026-00002"));
  await open("LM-2026-00002");
  expect(screen.getByText(/Refused: approve_case is not a tool this agent may use/)).toBeInTheDocument();
});

test.each([
  ["STOPPED_STEPS", /step limit.*standard checks supplied the result/i],
  ["STOPPED_TIME", /time limit.*standard checks supplied the result/i],
  ["STOPPED_REPEAT", /repeated a call.*standard checks supplied the result/i],
  ["FELL_BACK_UNAVAILABLE", /model was not available.*standard checks supplied the result/i],
  ["FELL_BACK_INVALID", /not valid.*standard checks supplied the result/i],
  ["DISABLED", /agents were off/i],
])("outcome %s says so in plain words", async (outcome, text) => {
  putCase(detail("LM-2026-00005", { agent_runs: [agentRun({ outcome, steps: outcome === "DISABLED" ? [] : agentRun().steps })] }));
  await open("LM-2026-00005");
  expect(screen.getByText(text)).toBeInTheDocument();
});

test("a case with no agent runs says no agent was used", async () => {
  putCase(detail("LM-2026-00006"));
  await open("LM-2026-00006");
  expect(screen.getByText(/No agent was used for this case/)).toBeInTheDocument();
});

test("rationale text that looks like markup is shown literally and creates no element", async () => {
  const evil = "<img src=x onerror=alert(1)><script>window.__pwned = true</script>";
  putCase(detail("LM-2026-00007", { agent_runs: [agentRun({ steps: [{ n: 1, tool: "list_documents", args: {}, allowed: true, result_summary: "[]", rationale: evil }] })] }));
  await open("LM-2026-00007");
  expect(screen.getByText(new RegExp(evil.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")))).toBeInTheDocument();
  expect(document.querySelector("img")).toBeNull();
  expect(document.querySelector("script")).toBeNull();
  expect((window as unknown as { __pwned?: boolean }).__pwned).toBeUndefined();
});

test("the activity sits inside the case screen with the flags and the recommendation", async () => {
  putCase(agentScenarios.confirmed("LM-2026-00002"));
  await open("LM-2026-00002");
  const main = screen.getByRole("main");
  for (const name of ["Flags for you to acknowledge", "Recommendation", "Agent activity"]) expect(within(main).getByRole("heading", { name })).toBeInTheDocument();
});


test("a replaced options explanation and an overridden hardship value are each shown plainly", async () => {
  putCase(detail("LM-2026-00008", { agent_runs: [agentRun({ agent: "OPTIONS", reconciliation: { replaced: [{ option: "FLEX_MOD", reason: "number: 1234.56 is not in the engine result" }] } }),
    agentRun({ agent: "HARDSHIP_INCOME", reconciliation: { overridden: [{ field: "hardship_class", agent: "PERMANENT", standard: "TEMPORARY" }], observations: ["AGENT_DISAGREES"] } })] }));
  renderApp("/reviewer/case/LM-2026-00008");
  await screen.findByRole("heading", { name: "Agent activity" });
  expect(screen.getByText(/Agent explanation replaced by a standard sentence: FLEX_MOD \(number: 1234.56/)).toBeInTheDocument();
  expect(screen.getByText(/The agent said hardship_class = PERMANENT; the standard checks' value TEMPORARY was used/)).toBeInTheDocument();
  expect(screen.getByText(/Options agent/)).toBeInTheDocument();
  expect(screen.getByText(/Hardship income agent/)).toBeInTheDocument();
});
