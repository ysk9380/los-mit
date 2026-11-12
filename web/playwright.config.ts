import { execFileSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { defineConfig } from "@playwright/test";

const root = resolve(import.meta.dirname, "..");
// every run starts the real API on a fresh, empty state folder, so runs never depend on an earlier one
const state = mkdtempSync(join(tmpdir(), "lossmit-e2e-"));

// The agent specs need a real model. They get their own API (port 8001) and dev server (port 5175), and run only when Ollama answers;
// otherwise the project is left out and the report says it was not run (a skipped test is not a passed one).
const ollama = (() => {
  try { execFileSync("curl", ["-s", "-m", "2", "http://localhost:11434/api/tags"], { stdio: "pipe" }); return true; } catch { return false; }
})();
process.env.OLLAMA_UP = ollama ? "1" : "";
const agentState = mkdtempSync(join(tmpdir(), "lossmit-e2e-agents-"));

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  fullyParallel: false,
  timeout: 60_000,
  reporter: [["list"]],
  use: { browserName: "chromium", trace: "retain-on-failure" },
  projects: [
    { name: "real", testMatch: /(demo|denial|layout)\.spec\.ts/, use: { baseURL: "http://127.0.0.1:5173" } },
    { name: "mock", testMatch: /mock\.spec\.ts/, use: { baseURL: "http://127.0.0.1:5174" } },
    ...(ollama ? [{ name: "agents", testMatch: /agents\.spec\.ts/, timeout: 900_000, use: { baseURL: "http://127.0.0.1:5175" } }] : []),
  ],
  webServer: [
    {
      // the real API: real graph, real files, no model (the deterministic path), development cases only
      command: `${join(root, ".venv/bin/python")} -m uvicorn loss_mit.api.app:create_app --factory --port 8000 --log-level warning`,
      cwd: root,
      url: "http://127.0.0.1:8000/openapi.json",
      reuseExistingServer: false,
      env: { LOSS_MIT_WORKFLOW_DIR: state, LOSS_MIT_BUILT_DIR: join(root, "data", "built"), LOSS_MIT_EVALUATION_MODE: "off" },
    },
    { command: "npm run dev", cwd: import.meta.dirname, url: "http://127.0.0.1:5173", reuseExistingServer: false },
    { command: "npx vite --mode mock --port 5174 --strictPort", cwd: import.meta.dirname, url: "http://127.0.0.1:5174", reuseExistingServer: false },
    ...(ollama ? [
      {
        command: `${join(root, ".venv/bin/python")} -m uvicorn loss_mit.api.app:create_app --factory --port 8001 --log-level warning`,
        cwd: root, url: "http://127.0.0.1:8001/openapi.json", reuseExistingServer: false,
        env: { LOSS_MIT_WORKFLOW_DIR: agentState, LOSS_MIT_BUILT_DIR: join(root, "data", "built"), LOSS_MIT_EVALUATION_MODE: "off",
               LOSS_MIT_OLLAMA_URL: "http://localhost:11434", LOSS_MIT_MODEL: "qwen2.5:7b", LOSS_MIT_CHECKER_MODEL: "llama3.2" },
      },
      { command: "npm run dev", cwd: import.meta.dirname, url: "http://127.0.0.1:5175", reuseExistingServer: false,
        env: { VITE_PORT: "5175", LOSS_MIT_API: "http://127.0.0.1:8001" } },
    ] : []),
  ],
});
