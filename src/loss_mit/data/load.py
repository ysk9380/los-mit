"""python -m loss_mit.data.load --source <canonical/csv folder> [--out data/built] [--strict]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .contract import ContractError
from .loader import SourceError, build


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="loss_mit.data.load")
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--out", type=Path, default=Path("data/built"))
    p.add_argument("--contract", type=Path, default=Path("config/data_contract.yaml"))
    p.add_argument("--strict", action="store_true", help="fail if the contract has not been reviewed")
    a = p.parse_args(argv)
    try:
        m = build(a.source, a.out, a.contract, strict=a.strict)
    except ContractError as e:
        print(f"CONTRACT GATE FAILED:\n{e}", file=sys.stderr)
        return 2
    except SourceError as e:
        print(f"SOURCE VALIDATION FAILED: {e}", file=sys.stderr)
        return 3
    print("Load OK")
    print(f"split: {m['_split']}")
    for db, tables in m["row_counts"].items():
        print(f"[{db}]")
        for t, n in tables.items():
            print(f"  {t}: {n}")
    print(f"excluded rows kept in answer key only: {m['_excluded']}")
    print(f"manifest: {a.out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
