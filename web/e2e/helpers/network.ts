import { expect, type Page, type Request } from "@playwright/test";

/** Records every request a page makes. The UI may talk only to its own origin, and only through /api for data. */
export function watchNetwork(page: Page, baseURL: string) {
  const seen: Request[] = [];
  page.on("request", (r) => seen.push(r));
  const origin = new URL(baseURL).origin;
  return {
    seen,
    assertOnlyApi() {
      const data = seen.filter((r) => ["fetch", "xhr", "websocket", "eventsource", "ping"].includes(r.resourceType()));
      expect(data.length).toBeGreaterThan(0);
      for (const r of data) {
        const u = new URL(r.url());
        expect(u.origin, `request to another host: ${r.url()}`).toBe(origin);
        expect(u.pathname.startsWith("/api/"), `data request outside /api: ${r.url()}`).toBe(true);
      }
      for (const r of seen) expect(new URL(r.url()).origin, `request to another host: ${r.url()}`).toBe(origin);
    },
    /** Borrower pages must never ask for the reviewer endpoints (/api/cases, /api/cases/{id}). */
    assertNoReviewerCalls() {
      const bad = seen.filter((r) => /^\/api\/cases(\/|$)/.test(new URL(r.url()).pathname));
      expect(bad.map((r) => r.url())).toEqual([]);
    },
    clear() { seen.length = 0; },
  };
}
