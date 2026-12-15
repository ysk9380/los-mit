"""Execution graph view: the case workflow graph with the path each case actually took, as one HTML page.

The graph comes from the compiled LangGraph, so it always matches the code. The path, model calls and pauses come from
the audit log (the record of truth); agent results from the workflow store. Used by the reviewer API
(GET /cases/{case_id}/execution) and by scripts/graph_view.py. It only reads; it never writes or calls a model.
"""
from __future__ import annotations

import html
import json
from datetime import datetime

AGENT_NODE = {"DOCUMENT": "documents", "HARDSHIP_INCOME": "hardship_income", "OPTIONS": "options"}
MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"


def graph_shape(compiled) -> tuple[list[str], list[tuple[str, str, bool]]]:
    """Nodes and edges of a compiled LangGraph (the running service's own graph, so it matches the code)."""
    g = compiled.get_graph()
    return list(g.nodes), [(e.source, e.target, bool(e.conditional)) for e in g.edges]


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s)


def summarize(rows, agent_rows=()) -> dict[str, dict]:
    """Per case: the ordered node visits with timing and what happened in each, the model calls, the agent runs and the
    draft. `rows` are audit entries in log order (dicts with case_id, ts, kind, node, name, input_json, output_json);
    `agent_rows` are agent_run rows from the workflow store (steps as `steps` or `steps_json`)."""
    cases: dict[str, dict] = {}
    for r in rows:
        c = cases.setdefault(r["case_id"], {"visits": [], "draft": None, "llm": 0, "tools": 0, "t0": r["ts"], "calls": [],
                                            "t_prev": r["ts"], "step": {}})
        visits = c["visits"]
        kind = r["kind"]
        cur = visits[-1] if visits else None
        if kind == "NODE_START":
            visits.append({"node": r["node"], "start": r["ts"], "end": None, "llm": 0, "tools": 0, "notes": []})
        elif kind == "NODE_END" and cur and cur["node"] == r["node"]:
            cur["end"] = r["ts"]
        elif kind == "AGENT_STEP":
            c["step"][r["node"]] = (json.loads(r["input_json"] or "{}") or {}).get("iteration")
        elif kind == "LLM_CALL" and cur:
            cur["llm"] += 1
            c["llm"] += 1
            call = model_call(r, c)
            cur["llm_secs"] = cur.get("llm_secs", 0) + call["secs"]
            c["calls"].append(call)
            if call["model"] and call["model"] not in c.setdefault("models", []):
                c["models"].append(call["model"])
        elif kind == "TOOL_CALL" and cur:
            cur["tools"] += 1
            c["tools"] += 1
        elif kind == "INTERRUPT" and cur:
            cur["notes"].append("paused: " + _short(json.loads(r["input_json"] or "{}")))
            cur["paused"] = True
        elif kind == "RESUME" and cur:
            cur["notes"].append("resumed: " + _short(json.loads(r["input_json"] or "{}")))
            cur["paused"] = False
        elif kind == "AGENT_STOP" and cur:
            cur["notes"].append(f"agent {r['name']} stopped: " + _short(json.loads(r["output_json"] or "{}")))
        elif kind == "STATE" and r["name"] == "draft":
            d = json.loads(r["output_json"] or "{}")
            c["draft"] = {"outcome": d.get("outcome"), "option": d.get("recommended_option"),
                          "second_review": d.get("requires_second_review"),
                          "cannot_decide": (d.get("detail") or {}).get("cannot_decide_reason")}
        c["t_last"] = c["t_prev"] = r["ts"]

    for r in agent_rows:
        c = cases.get(r["case_id"])
        if c is None:
            continue
        raw = r.get("steps")
        if raw is None:
            raw = json.loads(r.get("steps_json") or "[]")
        steps = [{"n": s.get("n"), "tool": s.get("tool"), "allowed": s.get("allowed"),
                  "why": (s.get("rationale") or "")[:200], "result": str(s.get("result_summary") or "")[:160]} for s in raw]
        c.setdefault("agents", []).append({"agent": r["agent"], "node": AGENT_NODE.get(r["agent"]), "run": r["run_no"],
                                           "attempt": r["attempt"], "model": r["model"], "outcome": r["outcome"],
                                           "seconds": r["seconds"], "steps": steps})
    return cases


def _clip(text, n: int) -> str:
    text = text if isinstance(text, str) else json.dumps(text, sort_keys=True, default=str)
    return text if len(text) <= n else text[:n] + f"… [{len(text) - n} more characters]"


def model_call(r, c) -> dict:
    """One LLM_CALL audit entry. The entry is written when the call returns, so its time is measured from the entry
    before it (the agent step or the previous tool call). Tool-calling calls are logged with (model, messages, tools);
    form-filling calls with (model, schema, prompt)."""
    inp = json.loads(r["input_json"] or "{}") or {}
    out = json.loads(r["output_json"] or "{}") or {}
    args = inp.get("args") or []
    secs = round((_ts(r["ts"]) - _ts(c["t_prev"])).total_seconds(), 2)
    call = {"n": len(c["calls"]) + 1, "node": r["node"], "label": r["name"], "step": c["step"].get(r["node"]),
            "at": round((_ts(r["ts"]) - _ts(c["t0"])).total_seconds() - secs, 1), "secs": secs,
            "model": out.get("model") or (args[0] if args else None)}
    if len(args) >= 3 and isinstance(args[1], list) and args[1] and isinstance(args[1][0], dict):     # agent step
        msgs, specs = args[1], args[2] or []
        last = msgs[-1]
        call.update(kind="agent", sent=len(msgs), tools_offered=len(specs),
                    last_role=last.get("role"), last_text=_clip(last.get("content") or "", 1500),
                    reply=_clip(out.get("content") or "", 1500),
                    calls=[{"name": t.get("name"), "args": _clip(t.get("args") or {}, 300)} for t in out.get("tool_calls") or []])
    else:                                                                                             # form filling
        prompt = args[2] if len(args) >= 3 else []
        human = [m[1] for m in prompt if isinstance(m, list) and m and m[0] == "human"]
        call.update(kind="form", schema=args[1] if len(args) >= 2 else None, sent=len(prompt), tools_offered=0,
                    last_role="human", last_text=_clip(human[-1] if human else "", 1500),
                    reply=_clip(out.get("result") if out.get("valid") else (out.get("error") or "invalid"), 1500),
                    calls=[], valid=out.get("valid"))
    return call


def _short(d) -> str:
    s = json.dumps(d, sort_keys=True)
    return s if len(s) <= 140 else s[:140] + "…"


def mermaid_for(nodes, edges, case) -> str:
    """Mermaid flowchart: visited nodes filled, traversed edges thick and numbered in the order they were taken."""
    visits = case["visits"]
    order = ["__start__"] + [v["node"] for v in visits]
    if not any(v.get("paused") for v in visits[-1:]) and visits and visits[-1]["node"] == "finalize":
        order.append("__end__")
    taken: dict[tuple[str, str], list[int]] = {}
    for i, (a, b) in enumerate(zip(order, order[1:]), 1):
        taken.setdefault((a, b), []).append(i)
    count: dict[str, int] = {}
    secs: dict[str, float] = {}
    for v in visits:
        count[v["node"]] = count.get(v["node"], 0) + 1
        if v["end"]:
            secs[v["node"]] = secs.get(v["node"], 0) + (_ts(v["end"]) - _ts(v["start"])).total_seconds()
    llm: dict[str, list] = {}
    for v in visits:
        if v["llm"]:
            e = llm.setdefault(v["node"], [0, 0.0])
            e[0] += v["llm"]
            e[1] += v.get("llm_secs", 0)
    agents = {a["node"]: a for a in case.get("agents", [])}
    paused_at = visits[-1]["node"] if visits and visits[-1].get("paused") else None

    def nid(n):
        return {"__start__": "START", "__end__": "END"}.get(n, n)

    lines = ["flowchart TD"]
    for n in nodes:
        if n == "__start__":
            lines.append("  START([start])")
        elif n == "__end__":
            lines.append("  END([end])")
        else:
            label = n
            if n in agents:
                a = agents[n]
                label += f"<br/><small>agent {a['agent']}: {a['outcome']}, {len(a['steps'])} steps</small>"
            if n in count:
                label += f"<br/><small>{count[n]}× · {secs.get(n, 0):.1f}s</small>"
            if llm.get(n):
                label += f"<br/><small>{llm[n][0]} model calls · {llm[n][1]:.1f}s in the model</small>"
            lines.append(f'  {n}["{label}"]')
    styles = []
    for i, (a, b, cond) in enumerate(edges):
        hit = taken.get((a, b))
        arrow = "-.->" if cond else "-->"
        lab = f"|{', '.join(map(str, hit))}|" if hit else ""
        lines.append(f"  {nid(a)} {arrow}{lab} {nid(b)}")
        styles.append(f"  linkStyle {i} stroke:{'#2f6fde' if hit else '#9aa3ad'},stroke-width:{3 if hit else 1}px"
                      + ("" if hit else ",opacity:0.55"))
    lines += styles
    lines += ["  classDef visited fill:#dbe7fb,stroke:#2f6fde,stroke-width:2px,color:#10233f",
              "  classDef idle fill:#f3f4f6,stroke:#c3c8ce,color:#6b7280",
              "  classDef stopped fill:#fde2e1,stroke:#c2372c,stroke-width:2px,color:#4a0f0b",
              "  classDef paused fill:#fdf0d5,stroke:#b7791f,stroke-width:3px,color:#3d2a05",
              "  classDef term fill:#e7eaee,stroke:#6b7280,color:#1f2937"]
    for n in nodes:
        if n in ("__start__", "__end__"):
            cls = "term"
        elif n == paused_at:
            cls = "paused"
        elif n == "agent_stopped" and visits and visits[-1]["node"] == n:
            cls = "stopped"
        elif n in agents and agents[n]["outcome"] != "COMPLETED":
            cls = "stopped"
        elif n in count:
            cls = "visited"
        else:
            cls = "idle"
        lines.append(f"  class {nid(n)} {cls}")
    return "\n".join(lines)


def build_page(nodes, edges, cases: dict, title_src: str, note: str = "") -> str:
    data = {}
    for cid, c in cases.items():
        t0 = _ts(c["t0"])
        rows = [{"i": i, "node": v["node"], "at": round((_ts(v["start"]) - t0).total_seconds(), 1),
                 "secs": round((_ts(v["end"]) - _ts(v["start"])).total_seconds(), 1) if v["end"] else None,
                 "llm": v["llm"], "tools": v["tools"], "notes": v["notes"]} for i, v in enumerate(c["visits"], 1)]
        last = c["visits"][-1] if c["visits"] else None
        stopped = [a["agent"] for a in c.get("agents", []) if a["outcome"] != "COMPLETED"]
        status = (f"paused at {last['node']}" if last and last.get("paused") else
                  "finished" if last and last["node"] == "finalize" else
                  f"stopped ({', '.join(stopped) or 'agent'})" if last and last["node"] == "agent_stopped" else
                  f"last node {last['node']}" if last else "no run")
        data[cid] = {"mermaid": mermaid_for(nodes, edges, c), "rows": rows, "agents": c.get("agents", []), "calls": c["calls"],
                     "draft": c["draft"], "model": ", ".join(c.get("models", [])) or "-", "llm": c["llm"], "tools": c["tools"],
                     "total": round((_ts(c["t_last"]) - t0).total_seconds(), 1), "status": status}
    payload = json.dumps(data).replace("</", "<\\/")
    return PAGE.replace("__DATA__", payload).replace("__SRC__", html.escape(title_src)).replace("__MERMAID__", MERMAID).replace("__NOTE__", html.escape(note))


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Case Execution Graph</title>
<style>
:root{--bg:#f7f8fa;--card:#fff;--ink:#16202c;--muted:#5d6876;--line:#e2e6ea;--accent:#2f6fde;--ok:#1f7a4d;--bad:#c2372c;--warn:#b7791f}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f141a;--card:#171e26;--ink:#e6ebf0;--muted:#9aa6b2;--line:#2a333d;--accent:#6b9cf0;--ok:#4fbf86;--bad:#f0776d;--warn:#e3a94b}}
:root[data-theme="dark"]{--bg:#0f141a;--card:#171e26;--ink:#e6ebf0;--muted:#9aa6b2;--line:#2a333d;--accent:#6b9cf0;--ok:#4fbf86;--bad:#f0776d;--warn:#e3a94b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}
header{padding:20px 16px 8px;max-width:1280px;margin:auto}h1{font-size:20px;margin:0 0 4px}.sub{color:var(--muted);font-size:12.5px;word-break:break-all}
main{max-width:1280px;margin:auto;padding:8px 16px 40px;display:grid;gap:16px;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr)}
@media (max-width:900px){main{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:10px}
select{font:inherit;padding:6px 8px;border-radius:6px;border:1px solid var(--line);background:var(--card);color:var(--ink)}
.kpi{display:flex;flex-wrap:wrap;gap:8px}.k{border:1px solid var(--line);border-radius:8px;padding:6px 10px}.k b{display:block;font-size:15px}.k span{color:var(--muted);font-size:11.5px}
#graph{overflow:auto}#graph svg{max-width:100%;height:auto}
table{width:100%;border-collapse:collapse;font-size:12.5px}th,td{text-align:left;padding:6px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted);font-weight:600}
.num{text-align:right;font-variant-numeric:tabular-nums}.note{color:var(--muted);font-size:11.5px;word-break:break-word}
.pill{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;border:1px solid currentColor}
.ok{color:var(--ok)}.bad{color:var(--bad)}.warn{color:var(--warn)}
details{border-top:1px solid var(--line);padding:8px 0}summary{cursor:pointer;font-weight:600}
.legend{display:flex;flex-wrap:wrap;gap:12px;color:var(--muted);font-size:12px;margin-top:8px}.sw{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:-2px;margin-right:4px;border:2px solid}
h2{font-size:14px;margin:0 0 8px}.wide{grid-column:1/-1}
.tl{position:relative;height:10px;background:var(--line);border-radius:5px;min-width:80px}.tl i{position:absolute;top:0;height:10px;border-radius:5px;background:var(--accent);min-width:3px}
.call{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px}pre{white-space:pre-wrap;word-break:break-word;font-size:11.5px;margin:4px 0;padding:8px;border-radius:6px;background:var(--bg);border:1px solid var(--line);max-height:260px;overflow:auto}
tr.open-row td{border-bottom:none}
</style></head><body>
<header><h1>Case execution graph</h1><div class="sub">Source: __SRC__ · graph from the compiled LangGraph, path from the audit log __NOTE__</div></header>
<main>
<section class="card"><div class="bar"><label>Case <select id="case"></select></label><div class="kpi" id="kpi"></div></div>
<div id="graph"></div>
<div class="legend"><span><i class="sw" style="background:#dbe7fb;border-color:#2f6fde"></i>visited</span><span><i class="sw" style="background:#fdf0d5;border-color:#b7791f"></i>paused here (waiting for a person)</span><span><i class="sw" style="background:#fde2e1;border-color:#c2372c"></i>agent stopped</span><span><i class="sw" style="background:#f3f4f6;border-color:#c3c8ce"></i>not visited</span><span>edge numbers = order taken · dashed = conditional route</span></div>
</section>
<section class="card"><h2>Path, step by step</h2><table><thead><tr><th>#</th><th>Node</th><th class="num">At s</th><th class="num">Took s</th><th class="num">Model</th><th class="num">Tools</th></tr></thead><tbody id="rows"></tbody></table>
<h2 style="margin-top:16px">Agents</h2><div id="agents"></div></section>
<section class="card wide"><h2>Model calls</h2><div class="note" style="margin-bottom:8px">Every model call in the audit log, in order. The bar shows when it ran within the case and how long it took. Open a row for what was sent last and the full reply.</div>
<table><thead><tr><th>#</th><th>Where</th><th>Model</th><th class="num">Took s</th><th style="width:28%">When</th><th>Reply</th></tr></thead><tbody id="calls"></tbody></table></section>
</main>
<script src="__MERMAID__"></script>
<script>
const DATA=__DATA__;
const dark=()=>document.documentElement.dataset.theme==="dark"||(document.documentElement.dataset.theme!=="light"&&matchMedia("(prefers-color-scheme: dark)").matches);
mermaid.initialize({startOnLoad:false,theme:dark()?"dark":"neutral",flowchart:{htmlLabels:true,curve:"basis"},securityLevel:"strict"});
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const sel=document.getElementById("case");
Object.keys(DATA).sort().forEach(c=>sel.add(new Option(c,c)));
let n=0;
async function show(cid){
  const d=DATA[cid];
  const dr=d.draft||{};
  const kp=[["status",d.status],["outcome",dr.outcome||"-"],["option",dr.option||"-"],["model",d.model],["model calls",d.llm],["tool calls",d.tools],["elapsed s",d.total]];
  document.getElementById("kpi").innerHTML=kp.map(([k,v])=>`<div class="k"><b>${esc(v)}</b><span>${esc(k)}</span></div>`).join("");
  document.getElementById("calls").innerHTML=calls(d);
  const {svg}=await mermaid.render("g"+(n++),d.mermaid);
  document.getElementById("graph").innerHTML=svg;
  document.getElementById("rows").innerHTML=d.rows.map(r=>`<tr><td>${r.i}</td><td>${esc(r.node)}${r.notes.map(x=>`<div class="note">${esc(x)}</div>`).join("")}</td><td class="num">${r.at}</td><td class="num">${r.secs??"open"}</td><td class="num">${r.llm}</td><td class="num">${r.tools}</td></tr>`).join("");
  document.getElementById("agents").innerHTML=d.agents.length?d.agents.map(a=>`<details ${a.outcome!=="COMPLETED"?"open":""}><summary>${esc(a.agent)} <span class="pill ${a.outcome==="COMPLETED"?"ok":"bad"}">${esc(a.outcome)}</span> <span class="note">${esc(a.model)} · ${a.steps.length} steps · ${a.seconds}s${a.attempt>1?" · attempt "+a.attempt:""}</span></summary>
   <table><thead><tr><th>#</th><th>Tool</th><th>Why (the model's words)</th></tr></thead><tbody>${a.steps.map(s=>`<tr><td>${esc(s.n)}</td><td>${esc(s.tool||"(none)")}${s.allowed===false?' <span class="pill bad">refused</span>':""}<div class="note">${esc(s.result)}</div></td><td class="note">${esc(s.why)}</td></tr>`).join("")}</tbody></table></details>`).join(""):'<div class="note">No agent runs recorded.</div>';
}
function calls(d){
  const T=Math.max(d.total,0.1);
  return d.calls.length?d.calls.map(c=>{
    const where=`${esc(c.node)}${c.step?` <span class="note">step ${c.step}</span>`:""}${c.kind==="form"?` <span class="note">form ${esc(c.schema)}</span>`:""}`;
    const reply=c.kind==="form"?`<span class="pill ${c.valid?"ok":"bad"}">${c.valid?"valid":"invalid"}</span>`:
      (c.calls.length?c.calls.map(t=>`<span class="call">${esc(t.name)}</span>`).join(", "):`<span class="note">no tool called</span>`);
    const bar=`<div class="tl"><i style="left:${(100*c.at/T).toFixed(2)}%;width:${(100*c.secs/T).toFixed(2)}%"></i></div>`;
    const detail=`<details><summary class="note">sent ${c.sent} message${c.sent===1?"":"s"}${c.tools_offered?`, ${c.tools_offered} tools offered`:""}</summary>
      <div class="note">last message (${esc(c.last_role)}):</div><pre>${esc(c.last_text)}</pre>
      <div class="note">reply:</div><pre>${esc(c.reply||"(no text)")}</pre>
      ${c.calls.length?`<div class="note">tool calls requested:</div><pre>${c.calls.map(t=>esc(t.name+" "+t.args)).join("\n")}</pre>`:""}</details>`;
    return `<tr><td>${c.n}</td><td>${where}</td><td class="note">${esc(c.model)}</td><td class="num">${c.secs.toFixed(2)}</td><td>${bar}</td><td>${reply}${detail}</td></tr>`;
  }).join(""):'<tr><td colspan="6" class="note">No model calls recorded.</td></tr>';
}
sel.onchange=()=>show(sel.value);
show(sel.value);
</script></body></html>"""


