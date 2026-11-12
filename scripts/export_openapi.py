"""Write the API's OpenAPI schema to web/openapi.json (spec 004). The web client is generated from this file.
  python scripts/export_openapi.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

OUT = ROOT / "web" / "openapi.json"


def schema() -> dict:
    from loss_mit.api.app import create_app
    return create_app(object()).openapi()   # no service is created: the schema does not need one


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(schema(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
