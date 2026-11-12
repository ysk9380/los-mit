import type { ReactNode } from "react";
import { words } from "./format";

type Json = null | string | number | boolean | Json[] | { [k: string]: Json };
const MAX_DEPTH = 2;

/** Parses a tool result. The server shortens long results with an ellipsis, so those cannot be parsed and are shown as they are. */
export function parseResult(text: string | null | undefined): { ok: true; value: Json } | { ok: false; raw: string } {
  const raw = text ?? "";
  if (raw.endsWith("…")) return { ok: false, raw };
  try { return { ok: true, value: JSON.parse(raw) as Json }; } catch { return { ok: false, raw }; }
}

const isObj = (v: Json): v is { [k: string]: Json } => typeof v === "object" && v !== null && !Array.isArray(v);
const isScalar = (v: Json) => v === null || typeof v !== "object";
const scalar = (v: Json): string => (v === null ? "—" : typeof v === "boolean" ? (v ? "yes" : "no") : String(v));

/** Shows parsed JSON as text, tables and lists. Everything is rendered as React text, never as markup. */
export function Value({ value, depth = 0 }: { value: Json; depth?: number }): ReactNode {
  if (isScalar(value)) return <>{scalar(value)}</>;
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="muted">none</span>;
    if (value.every(isScalar)) return <>{value.map(scalar).join(", ")}</>;
    if (depth < MAX_DEPTH && value.every(isObj)) {
      const rows = value as { [k: string]: Json }[];
      const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
      return (
        <table className="nested">
          <thead><tr>{cols.map((c) => <th scope="col" key={c}>{words(c)}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{c in r ? <Value value={r[c]} depth={depth + 1} /> : "—"}</td>)}</tr>)}</tbody>
        </table>
      );
    }
  } else {
    const keys = Object.keys(value);
    if (keys.length === 0) return <span className="muted">none</span>;
    if (depth < MAX_DEPTH) {
      return (
        <table className="nested">
          <tbody>{keys.map((k) => <tr key={k}><th scope="row">{words(k)}</th><td><Value value={value[k]} depth={depth + 1} /></td></tr>)}</tbody>
        </table>
      );
    }
  }
  return <code>{JSON.stringify(value)}</code>;
}

/** A tool result or argument set from its JSON text. Empty values read as "none"; unparseable text is shown unchanged. */
export function ResultView({ text }: { text: string | null | undefined }) {
  const p = parseResult(text);
  if (p.ok) return <Value value={p.value} />;
  return <span>{p.raw}{p.raw.endsWith("…") && <span className="muted"> (shortened by the system)</span>}</span>;
}
