"""Add the Claude model prices to the local Langfuse so it can show a cost per model call, per trace (case run) and per run.

Langfuse computes cost = tokens x price for each model call whose model name matches a definition. Its built-in list has no
price for the Claude 5.5 models, so this script adds them once. It skips a model that already has a definition, so running it
again changes nothing. Reads the Langfuse address and keys from .env (LOSS_MIT_LANGFUSE_URL / _PUBLIC_KEY / _SECRET_KEY).

    .venv/bin/python scripts/langfuse_model_prices.py

Prices are USD per token, from Anthropic's list prices (per million tokens):
  claude-sonnet-5-5  input $2,    output $10,   cache read $0.20, 5-minute cache write $2.50
  claude-haiku-5-5   input $0.10, output $0.50, cache read $0.01, 5-minute cache write $0.125
    (Haiku's rate for prompts of 100K tokens or fewer; longer prompts cost 5x. Case prompts here are far below 100K.)
Check them against https://www.anthropic.com/pricing before relying on the figures.
"""
from __future__ import annotations

import base64
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

M = 1_000_000
MODELS = {
    "claude-sonnet-5-5": {"input": 2 / M, "output": 10 / M, "cache_read_input_tokens": 0.20 / M,
                          "cache_creation_input_tokens": 2.50 / M},
    "claude-haiku-5-5": {"input": 0.10 / M, "output": 0.50 / M, "cache_read_input_tokens": 0.01 / M,
                         "cache_creation_input_tokens": 0.125 / M},
}


def client():
    from loss_mit.serve import parse_env_file
    env = parse_env_file((ROOT / ".env").read_text())
    host, pk, sk = (env.get(f"LOSS_MIT_LANGFUSE_{k}") for k in ("URL", "PUBLIC_KEY", "SECRET_KEY"))
    if not (host and pk and sk):
        raise SystemExit("Set LOSS_MIT_LANGFUSE_URL, _PUBLIC_KEY and _SECRET_KEY in .env first.")
    auth = "Basic " + base64.b64encode(f"{pk}:{sk}".encode()).decode()

    def call(method: str, path: str, body=None):
        req = urllib.request.Request(host.rstrip("/") + path, method=method,
                                     headers={"Authorization": auth, "Content-Type": "application/json"},
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()[:500]
        except OSError as e:
            raise SystemExit(f"Langfuse is not answering at {host}: {e}")
    return call


def main() -> int:
    call = client()
    st, d = call("GET", "/api/public/models?page=1&limit=100")
    if st != 200:
        raise SystemExit(f"could not list models ({st}): {d}")
    have = {m["modelName"] for m in d["data"]}
    for page in range(2, d["meta"]["totalPages"] + 1):
        have |= {m["modelName"] for m in call("GET", f"/api/public/models?page={page}&limit=100")[1]["data"]}
    for name, prices in MODELS.items():
        if name in have:
            print(f"{name}: already defined, left as is")
            continue
        body = {"modelName": name, "matchPattern": f"(?i)^{name}$", "unit": "TOKENS", "tokenizerId": None,
                "pricingTiers": [{"name": "Standard", "isDefault": True, "priority": 0, "conditions": [], "prices": prices}]}
        st, out = call("POST", "/api/public/models", body)
        if st >= 300:                                # older servers: input and output prices only
            body = {"modelName": name, "matchPattern": f"(?i)^{name}$", "unit": "TOKENS",
                    "inputPrice": prices["input"], "outputPrice": prices["output"]}
            st, out = call("POST", "/api/public/models", body)
        if st >= 300:
            raise SystemExit(f"{name}: Langfuse refused the definition ({st}): {out}")
        print(f"{name}: added ({', '.join(f'{k} ${v * M:g}/M' for k, v in prices.items())})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
