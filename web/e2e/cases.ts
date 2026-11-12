// Demo cases, chosen by running the borrower flow over all 160 development cases (spec 004 T053): every one went to
// "Under review" with every required document attached; none has an open flag. No answer key was read.
export const CASES = {
  approve: { ref: "LM-2026-00001", loan: "3153581317" },        // recommended: FHA standalone partial claim
  missing: { ref: "LM-2026-00002", loan: "3365404532" },        // recommended; the borrower leaves one document out
  edit: { ref: "LM-2026-00004", loan: "2278509071" },           // recommended, two or more eligible options
  reject: { ref: "LM-2026-00005", loan: "5289046483" },         // recommended, two or more eligible options
  denial: { ref: "LM-2026-00067", loan: "7814779032" },         // no retention option: a denial, needs a second reviewer
  // spare cases for the layout and keyboard checks, so no spec reuses another's case
  phone: { ref: "LM-2026-00007", loan: "9170600193" },
  phoneReviewer: { ref: "LM-2026-00008", loan: "2361035680" },
  keyboard: { ref: "LM-2026-00010", loan: "3955413584" },
  keyboardReviewer: { ref: "LM-2026-00012", loan: "3449601076" },
};
// cases for the agent spec, which has its own API and state folder (port 8001)
export const AGENT_CASES = {
  missing: { ref: "LM-2026-00002", loan: "3365404532" },    // the borrower leaves Bank Statement M2 out
  injection: { ref: "LM-2026-00001", loan: "3153581317" },  // a live instruction sentence is added to its hardship letter
};
export const HELD_OUT_LOAN = "9474845185";   // a loan number from the held-out set: must behave exactly like an unknown one
export const UNKNOWN_LOAN = "9999999999";
