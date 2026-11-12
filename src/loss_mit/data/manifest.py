from __future__ import annotations

import hashlib
import json
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(path: Path, source: Path, built: dict[str, Path], counts: dict, contract_version: int,
                   content_hashes: dict) -> dict:
    manifest = {
        "contract_version": contract_version,
        "source_files": {p.name: sha256_file(p) for p in sorted(source.glob("*.csv"))},
        "built_files": {name: sha256_file(p) for name, p in sorted(built.items())},
        "row_counts": counts,
        "content_hashes": content_hashes,
    }
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest
