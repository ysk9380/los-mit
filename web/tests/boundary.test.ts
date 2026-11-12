/** Boundary rules from contracts/ui-routes.md. They scan the source, so a violation fails the build for good. */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const SRC = join(__dirname, "..", "src");

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? files(p) : /\.(ts|tsx)$/.test(f) ? [p] : [];
  });
}
const all = files(SRC).map((p) => ({ path: relative(SRC, p), text: readFileSync(p, "utf8") }));
const noGenerated = all.filter((f) => f.path !== join("api", "schema.d.ts"));
const strip = (t: string) => t.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");

test("network calls exist only under src/api", () => {
  const bad = noGenerated.filter((f) => !f.path.startsWith("api" + "/") && !f.path.startsWith("mocks" + "/")).filter((f) =>
    /\bfetch\s*\(|XMLHttpRequest|new\s+WebSocket|EventSource|sendBeacon/.test(strip(f.text)),
  );
  expect(bad.map((f) => f.path)).toEqual([]);
});

test("nothing renders or evaluates markup or code from data", () => {
  const bad = noGenerated.filter((f) => /dangerouslySetInnerHTML|\.innerHTML|\beval\s*\(|new\s+Function\s*\(/.test(strip(f.text)));
  expect(bad.map((f) => f.path)).toEqual([]);
});

test("no backend, node or database module is imported by the app", () => {
  const bad = noGenerated.filter((f) =>
    /from\s+["'](node:[^"']+|fs|path|child_process|sqlite3?|better-sqlite3|\.\.\/\.\.\/\.\.[^"']*)["']/.test(f.text),
  );
  expect(bad.map((f) => f.path)).toEqual([]);
});

test("borrower pages never use the reviewer endpoints", () => {
  const bad = noGenerated.filter((f) => f.path.startsWith("borrower" + "/")).filter((f) => /["'`]\/cases[\/"'`{]|["'`]\/cases["'`]/.test(f.text));
  expect(bad.map((f) => f.path)).toEqual([]);
});

test("the app source exists (the scan is not vacuous)", () => {
  expect(all.length).toBeGreaterThan(3);
  expect(all.some((f) => f.path === join("api", "client.ts"))).toBe(true);
});
