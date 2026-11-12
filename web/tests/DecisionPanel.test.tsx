import { screen, within } from "@testing-library/react";
import { vi } from "vitest";
import { putCase, rv, scenarios } from "../src/mocks/reviewer-fixtures";
import { renderApp } from "./helpers";

const open = async (id: string) => { const r = renderApp(`/reviewer/case/${id}`); await screen.findByRole("heading", { name: /Decision|Second review/ }); return r; };
const fillIn = async (user: ReturnType<typeof renderApp>["user"], name = "Dana Reviewer", reason = "Reviewed it.") => {
  if (name) await user.type(screen.getByLabelText("Your name"), name);
  if (reason) await user.type(screen.getByLabelText("Reason"), reason);
};

test("Approve, Edit and Reject each need a name, a reason and a tick for every open flag, and say what is missing", async () => {
  putCase(scenarios.injection_flag("LM-2026-00011"));
  const { user } = await open("LM-2026-00011");
  for (const button of [/^Approve$/, /Edit: change/, /^Reject/]) {
    await user.click(screen.getByRole("button", { name: button }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Enter your name.");
    expect(alert).toHaveTextContent("Enter a reason.");
    expect(alert).toHaveTextContent("Acknowledge every open flag: F-1.");
  }
  expect(rv.cases["LM-2026-00011"].reviews).toEqual([]);
});

test("Edit offers only the options the rules engine found eligible and needs one chosen", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = await open("LM-2026-00001");
  const options = within(screen.getByLabelText(/choose a different eligible option/i)).getAllByRole("option").map((o) => o.textContent);
  expect(options).toEqual(["Choose an option", "Fha standalone partial claim", "Fha mod partial claim"]);
  await fillIn(user);
  await user.click(screen.getByRole("button", { name: /Edit: change/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Choose the option to change to.");
  await user.selectOptions(screen.getByLabelText(/choose a different eligible option/i), "FHA_MOD_PARTIAL_CLAIM");
  await user.click(screen.getByRole("button", { name: /Edit: change/ }));
  expect(await screen.findByText(/Final outcome:/)).toHaveTextContent("Fha mod partial claim");
  expect(rv.cases["LM-2026-00001"].final_outcome).toBe("OPTION:FHA_MOD_PARTIAL_CLAIM");
});

test("a refusal from the system is shown in its own words and the case is unchanged", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = await open("LM-2026-00001");
  await fillIn(user, "System");
  await user.click(screen.getByRole("button", { name: /^Approve$/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent("a named human reviewer is required");
  expect(rv.cases["LM-2026-00001"].status).toBe("AWAITING_REVIEW");
  expect(rv.cases["LM-2026-00001"].reviews).toEqual([]);
  expect(screen.getByRole("button", { name: /^Approve$/ })).toBeEnabled();
});

test("a draft that is out of date offers Re-run and no decision buttons, and Re-run restores the choices", async () => {
  putCase({ ...scenarios.recommended("LM-2026-00001"), status: "NEEDS_RERUN" });
  const { user } = await open("LM-2026-00001");
  expect(screen.getByText(/out of date/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /^Approve$/ })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Re-run the case" }));
  expect(await screen.findByRole("button", { name: /^Approve$/ })).toBeInTheDocument();
});

test("a draft that goes out of date while the reviewer reads shows the system's message and offers Re-run", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = await open("LM-2026-00001");
  rv.cases["LM-2026-00001"].status = "NEEDS_RERUN";       // a document arrived meanwhile
  await fillIn(user);
  await user.click(screen.getByRole("button", { name: /^Approve$/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent("the draft is out of date; re-run the case");
  expect(await screen.findByRole("button", { name: "Re-run the case" })).toBeInTheDocument();
});

test("a case with no recommendation offers no Approve, only a recorded referral or a rejection", async () => {
  putCase(scenarios.cannot_decide("LM-2026-00181"));
  await open("LM-2026-00181");
  expect(screen.queryByRole("button", { name: /^Approve$/ })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Record referral (no decision)" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /^Reject/ })).toBeInTheDocument();
  expect(screen.queryByLabelText(/choose a different eligible option/i)).not.toBeInTheDocument();
});

test("a final case shows no decision controls", async () => {
  putCase({ ...scenarios.recommended("LM-2026-00001"), status: "FINAL", final_outcome: "OPTION:FLEX_MOD" });
  await open("LM-2026-00001");
  expect(screen.getByText(/This case is final/)).toBeInTheDocument();
  expect(screen.queryByLabelText("Your name")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Approve|Reject|Edit|Agree|Disagree/ })).not.toBeInTheDocument();
});

test("the panel says names are not authenticated, and a success shows who decided, when and why", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = await open("LM-2026-00001");
  expect(screen.getByText(/Reviewer names are not authenticated/)).toBeInTheDocument();
  await fillIn(user, "Dana Reviewer", "Figures match the record.");
  await user.click(screen.getByRole("button", { name: /^Approve$/ }));
  expect(await screen.findByRole("status")).toHaveTextContent("Recorded: Accept by Dana Reviewer. Reason: Figures match the record.");
  const history = screen.getByRole("heading", { name: "Review history" }).parentElement!;
  expect(history).toHaveTextContent("Dana Reviewer");
  expect(history).toHaveTextContent("Figures match the record.");
  expect(history.textContent).toMatch(/\d{4}-\d{2}-\d{2}T/);   // the time it was recorded
  expect(screen.getByText(/Final outcome:/)).toBeInTheDocument();
});

test("acknowledging every flag lets the decision through", async () => {
  putCase(scenarios.injection_flag("LM-2026-00011"));
  const { user } = await open("LM-2026-00011");
  await fillIn(user);
  await user.click(screen.getByLabelText(/I have read flag F-1/));
  await user.click(screen.getByRole("button", { name: /^Approve$/ }));
  expect(await screen.findByText(/Final outcome:/)).toBeInTheDocument();
  expect(rv.cases["LM-2026-00011"].findings[0].acknowledged_by).toBe("Dana Reviewer");
});

test("a second click while a request is in flight does not send twice", async () => {
  putCase(scenarios.recommended("LM-2026-00001"));
  const { user } = await open("LM-2026-00001");
  await fillIn(user);
  const spy = vi.spyOn(globalThis, "fetch");
  await user.dblClick(screen.getByRole("button", { name: /^Approve$/ }));
  await screen.findByText(/Final outcome:/);
  const decisions = spy.mock.calls.filter(([r]) => r instanceof Request && r.method === "POST" && r.url.endsWith("/decision"));
  expect(decisions).toHaveLength(1);
  expect(rv.cases["LM-2026-00001"].reviews).toHaveLength(1);
  spy.mockRestore();
});
