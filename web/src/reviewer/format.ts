/** Plain formatting helpers. No figure is computed here: values are shown exactly as the system returns them. */
export function ageOf(createdAt: string, now: number = Date.now()): string {
  const mins = Math.max(0, Math.floor((now - Date.parse(createdAt)) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min`;
  const h = Math.floor(mins / 60);
  return h < 48 ? `${h} h` : `${Math.floor(h / 24)} d`;
}
export const words = (s: string | null | undefined) => (s ?? "").replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
export const STATUS_BADGE: Record<string, string> = {
  AWAITING_REVIEW: "warn", AWAITING_SECOND_REVIEW: "warn", NEEDS_RERUN: "warn", AWAITING_DOCUMENTS: "info",
  RUNNING: "info", FINAL: "ok", FAILED: "bad", AGENT_STOPPED: "bad",
};
export const reviewerName = {
  get: (): string => { try { return sessionStorage.getItem("reviewer") ?? ""; } catch { return ""; } },
  set: (v: string) => { try { sessionStorage.setItem("reviewer", v); } catch { /* storage unavailable */ } },
};
