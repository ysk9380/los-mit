import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_committed_schema_equals_the_apps_schema():
    """web/openapi.json is what the client is generated from; it must equal the running app's schema."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import export_openapi
    committed = json.loads((ROOT / "web" / "openapi.json").read_text())
    assert committed == json.loads(json.dumps(export_openapi.schema())), \
        "web/openapi.json is out of date: run `python scripts/export_openapi.py && cd web && npm run gen:api`"


def test_the_script_writes_the_same_file(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import export_openapi
    monkeypatch.setattr(export_openapi, "OUT", tmp_path / "o.json")
    monkeypatch.setattr(export_openapi, "ROOT", tmp_path)
    export_openapi.main()
    assert json.loads((tmp_path / "o.json").read_text()) == json.loads(json.dumps(export_openapi.schema()))
