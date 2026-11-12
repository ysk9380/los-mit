# Test run record (spec 001)

Run 2026-11-05 from a clean state: `.venv` and `data/built` deleted, dependencies reinstalled from `requirements.txt`, loader run, then `pytest tests -q`.

- Python 3.14.7. Pinned versions in `requirements.txt` are newer than first planned (SQLAlchemy 2.1.8, pydantic 2.14.3), because pydantic 2.10 has no Python 3.14 wheel and no 3.12 interpreter could be downloaded (certificate error).
- `python -m loss_mit.data.load --source data/source`: exit 0. Split 160 DEVELOPMENT / 60 HOLDOUT. case_inputs: documents 1,674, cases 220. answer_key: missing_documents 58, ground_truth 220.
- Second load: manifest byte-identical.
- `--strict`: exit 2 with "contract not reviewed". This is the intended behaviour until T036.
- `pytest tests -q`: **39 passed**, 0 failed, 0 skipped.

## Not yet done
- T036 human review of `config/data_contract.yaml` (`reviewed_by` is empty).
- T037 owner confirmation that `extracted_fields_json` is OCR-style output.

## Definition of Done (constitution)
1. Tests exist and pass: yes (39).
2. Decisions cite rule id and document page: not applicable here (no decisions). Page citations are preserved in `DocumentRecord.page_citation`.
3. Audit log written: yes for held-out reads, denials and refused writes (`access_log.db`).
4. Principles I-III: no decisions made; documents carry injected text as data only.
