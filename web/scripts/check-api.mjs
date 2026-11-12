// Fails (exit 1) if src/api/schema.d.ts is not exactly what openapi-typescript generates from openapi.json.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const tmp = join(mkdtempSync(join(tmpdir(), "check-api-")), "schema.d.ts");
execFileSync("npx", ["openapi-typescript", "openapi.json", "-o", tmp], { stdio: "pipe" });
const fresh = readFileSync(tmp, "utf8");
const committed = readFileSync("src/api/schema.d.ts", "utf8");
if (fresh !== committed) {
  console.error("src/api/schema.d.ts is out of date. Run: python scripts/export_openapi.py && npm run gen:api");
  process.exit(1);
}
console.log("generated client matches openapi.json");
