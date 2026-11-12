import { screen, within } from "@testing-library/react";
import { agentRun, agentScenarios, detail, putCase } from "../src/mocks/reviewer-fixtures";
import { renderApp } from "./helpers";

const open = async (id: string) => { renderApp(`/reviewer/case/${id}`); await screen.findByRole("heading", { name: "Agent activity" }); };

test("steps are shown as a table in order: tool, parsed result, and the rationale labelled as the agent's unverified words", async () => {
  putCase(agentScenarios.confirmed("LM-2026-00002"));
  await open("LM-2026-00002");
  const table = screen.getByRole("table", { name: "Steps taken" });
  expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(
    ["Step", "Tool", "Arguments", "Result", "The agent's words, unverified"]);
  const rows = Array.from(table.querySelectorAll<HTMLElement>(":scope > tbody > tr"));        // top-level rows only; results hold nested tables
  const cellsOf = (r: HTMLElement) => Array.from(r.querySelectorAll<HTMLElement>(":scope > td"));
  expect(rows.map((r) => cellsOf(r)[1].textContent)).toEqual(["check_completeness", "scan_instructions", "submit_answer"]);
  const first = cellsOf(rows[0]);
  expect(within(first[3]).getByRole("rowheader", { name: "Missing" })).toBeInTheDocument();      // {"missing":[...]} parsed into a row
  expect(first[3]).toHaveTextContent("BANK_STATEMENT_M2");
  expect(first[3]).not.toHaveTextContent('{"missing"');                                          // no raw JSON
  expect(first[4]).toHaveTextContent("start with what is required");
  expect(cellsOf(rows[1])[3]).toHaveTextContent("none");                      // "[]" reads as none
  expect(cellsOf(rows[2])[2]).toHaveTextContent("BANK_STATEMENT_M2");         // arguments parsed too
  expect(screen.getByText(/Document agent \(qwen2.5:7b\)/)).toBeInTheDocument();
  expect(screen.getByText(/Completed in 3 steps/)).toBeInTheDocument();
});

test("a list of objects in a result becomes a nested table with one column per field", async () => {
  putCase(detail("LM-2026-00009", { agent_runs: [agentRun({ steps: [{ n: 1, tool: "list_documents", args: {}, allowed: true, rationale: "",
    result_summary: '[{"document_type":"PAYSTUB_1","ocr_confidence":0.91},{"document_type":"PAYSTUB_2","ocr_confidence":0.52}]' }] })] }));
  await open("LM-2026-00009");
  const nested = within(screen.getByRole("table", { name: "Steps taken" })).getAllByRole("table")[0];
  expect(within(nested).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Document type", "Ocr confidence"]);
  expect(within(nested).getAllByRole("row").map((r) => r.textContent)).toEqual(["Document typeOcr confidence", "PAYSTUB_10.91", "PAYSTUB_20.52"]);
});

test("a result the system shortened, or that is not JSON, is shown as it is and says so", async () => {
  putCase(detail("LM-2026-00010", { agent_runs: [agentRun({ steps: [
    { n: 1, tool: "list_documents", args: {}, allowed: true, rationale: "", result_summary: '[{"document_type":"PAYSTUB_1","ocr_conf…' },
    { n: 2, tool: "submit_answer", args: {}, allowed: true, rationale: "", result_summary: "answer accepted" }] })] }));
  await open("LM-2026-00010");
  expect(screen.getByText(/\[\{"document_type":"PAYSTUB_1","ocr_conf…/)).toBeInTheDocument();
  expect(screen.getByText(/shortened by the system/)).toBeInTheDocument();
  expect(screen.getByText("answer accepted")).toBeInTheDocument();
});

test("each finding says who found it", async () => {
  putCase(agentScenarios.confirmed("LM-2026-00002"));
  await open("LM-2026-00002");
  expect(screen.getByText(/Found by: agent and checks/)).toBeInTheDocument();
  putCase(agentScenarios.forgetful("LM-2026-00003"));
  renderApp("/reviewer/case/LM-2026-00003");
  expect(await screen.findByText(/Found by: checks/)).toBeInTheDocument();
});

test("confirmed, added and discarded claims are rows in one table", async () => {
  putCase(detail("LM-2026-00004", { agent_runs: [agentRun({ reconciliation: {
    confirmed: [{ category: "missing", item: "A_DOC" }], added: [{ category: "stale", item: "B_DOC", note: "missed by the agent" }],
    discarded: [{ category: "illegible", item: "C_DOC", note: "claimed by the agent, not confirmed by the checks" }] } })] }));
  await open("LM-2026-00004");
  const rows = within(screen.getByRole("table", { name: /What the standard checks did/ })).getAllByRole("row").slice(1).map((r) => r.textContent);
  expect(rows).toEqual([
    "Confirmed by the checksMissing: A_DOC—",
    "Missed by the agent, added by the checksStale: B_DOCmissed by the agent",
    "Claimed by the agent, not confirmedIllegible: C_DOCclaimed by the agent, not confirmed by the checks"]);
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
  expect(screen.getByText("Agent explanation replaced by a standard sentence")).toBeInTheDocument();
  expect(screen.getByText(/number: 1234.56 is not in the engine result/)).toBeInTheDocument();
  expect(screen.getByText("Agent said PERMANENT; used TEMPORARY")).toBeInTheDocument();
  expect(screen.getByText(/Options agent/)).toBeInTheDocument();
  expect(screen.getByText(/Hardship income agent/)).toBeInTheDocument();
});
