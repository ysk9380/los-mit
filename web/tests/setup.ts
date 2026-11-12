import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";
import { resetMockState } from "../src/mocks/fixtures";
import { resetReviewerState } from "../src/mocks/reviewer-fixtures";
import { server } from "../src/mocks/server";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetMockState();
  resetReviewerState();
  try { sessionStorage.clear(); } catch { /* not available */ }
});
afterAll(() => server.close());
