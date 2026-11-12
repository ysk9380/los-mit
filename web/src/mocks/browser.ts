import { setupWorker } from "msw/browser";
import { handlers } from "./handlers";
import { putCase, scenarios } from "./reviewer-fixtures";

// mock mode starts with a few reviewer cases so the workbench has something to show
putCase(scenarios.recommended("LM-2026-00001"));
putCase(scenarios.denial("LM-2026-00067"));
putCase(scenarios.injection_flag("LM-2026-00011"));
putCase(scenarios.checker_dispute("LM-2026-00012"));
putCase(scenarios.cannot_decide("LM-2026-00181"));
putCase(scenarios.out_of_scope("LM-2026-00201"));

export const worker = setupWorker(...handlers);
