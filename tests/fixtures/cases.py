import csv
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "data" / "source"


def _dev_cases():
    gt = {r["case_id"]: r for r in csv.DictReader(open(SOURCE / "ground_truth.csv"))}
    return {k for k, v in gt.items() if v["dataset_split"] == "DEVELOPMENT"}


def clean_dev_cases(limit=1):
    """Development cases whose every listed document was received, is readable (OCR >= 0.80) and recent enough.
    Chosen from SUBMITTED fields only, independently of the detectors under test."""
    from datetime import date
    dev, docs, apps = _dev_cases(), {}, {}
    for d in csv.DictReader(open(SOURCE / "documents.csv")):
        docs.setdefault(d["case_id"], []).append(d)
    for a in csv.DictReader(open(SOURCE / "applications.csv")):
        apps[a["case_id"]] = a
    out = []
    for cid in sorted(dev):
        rows, ref = docs.get(cid, []), date.fromisoformat(apps[cid]["application_received_date"])
        ok = all(r["received_date"] and float(r["ocr_confidence"] or 0) >= 0.80
                 and (ref - date.fromisoformat(r["document_date"])).days <= 80 for r in rows)
        has_page = all("page_citation" in json.loads(r["extracted_fields_json"]) for r in rows if r["extracted_fields_json"])
        if rows and ok and has_page:
            out.append(cid)
        if len(out) >= limit:
            break
    return out
