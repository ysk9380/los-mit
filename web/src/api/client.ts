// The ONLY place in the UI that makes network requests (boundary rule 1, contracts/ui-routes.md).
//
// Regenerate after any API change:
//   python scripts/export_openapi.py && cd web && npm run gen:api
// `npm run check:api` fails if src/api/schema.d.ts no longer matches openapi.json.
import createClient from "openapi-fetch";
import type { paths } from "./schema";

// `fetch` is looked up at call time (not captured when this module loads) so a request interceptor installed later,
// such as the mock server in tests and mock mode, still sees every call.
export const api = createClient<paths>({
  baseUrl: `${globalThis.location?.origin ?? "http://localhost"}/api`,
  fetch: (request: Request) => globalThis.fetch(request),
});

export type { paths };
