import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { server } from "../src/mocks/server";
import { renderApp } from "./helpers";

// The UI cannot tell an unknown reference from a held-out one: the system answers both with the same 404 and the screens
// show one message. (Proof against the real system, with a real held-out loan number, is in e2e/denial.spec.ts.)
const same404 = () => HttpResponse.json({ error: { code: "CASE_NOT_FOUND", message: "case not found", detail: {} } }, { status: 404 });

test("the borrower lookup shows the identical message for two different 404 loan numbers", async () => {
  server.use(http.post("/api/borrower/lookup", same404));
  const texts: string[] = [];
  for (const loan of ["1111111111", "2222222222"]) {
    const { user, unmount } = renderApp("/borrower");
    await user.type(screen.getByLabelText("Loan number"), loan);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    texts.push((await screen.findByText(/could not find that loan/)).textContent ?? "");   // wait for the message itself
    unmount();
  }
  expect(texts[0]).toBe(texts[1]);
  expect(texts[0]).toBe("We could not find that loan. Check the number and try again.");
});

test("the reviewer detail shows the identical message for two different 404 references", async () => {
  server.use(http.get("/api/cases/:id", same404));
  const texts: string[] = [];
  for (const id of ["LM-2026-00003", "LM-0000-NOPE"]) {
    const { unmount } = renderApp(`/reviewer/case/${id}`);
    texts.push((await screen.findByRole("alert")).textContent ?? "");
    unmount();
  }
  expect(texts[0]).toBe(texts[1]);
  expect(texts[0]).toBe("We could not find that case.");
});

test("a borrower status page for an unknown reference shows the one message", async () => {
  sessionStorage.setItem("loan", "1111111111");
  renderApp("/borrower/case/LM-2026-00003");
  expect(await screen.findByRole("alert")).toHaveTextContent("We could not find that case. Check the case reference and loan number.");
});
