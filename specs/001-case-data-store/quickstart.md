# Quickstart: validate spec 001

## Prerequisites
- Python 3.12, a virtual environment, pinned requirements installed.
- Package at `../ProjectSpace/LossMit_Synthetic_Test_Data/canonical/csv`.

## 1. Build
```bash
python -m loss_mit.data.load --source ../ProjectSpace/LossMit_Synthetic_Test_Data/canonical/csv --strict
```
Expect: exit 0; report shows 220 cases, 160 DEVELOPMENT, 60 HOLDOUT; documents 1,674 loaded and 58 excluded; manifest written.

## 2. Idempotence
Run step 1 again, then compare `data/built/manifest.json`. Expect identical.

## 3. Read as a normal caller
```bash
python -c "from loss_mit.data.reads import *; s=get_case_snapshot('LM-2026-00001'); print(s.loan.current_piti, len(s.documents))"
```
Expect values matching the source CSV. Check there is no hardship_type or status label on any returned object.

## 4. Seal check
Request a held-out case ID in default mode. Expect `CaseNotFound`, identical text to a made-up ID, and an entry in `access_log.db`.

## 5. Tests
```bash
pytest tests/data -q
```
Expect all pass: counts and splits, foreign keys, contract coverage, no answer fields in models, import boundary, held-out lock, identical manifests.

## 6. Human review
Open `config/data_contract.yaml`, review the open items in [research.md](research.md), then fill `reviewed_by` and `reviewed_on`. Strict mode fails until then.

Links: [data-model.md](data-model.md), [contracts/](contracts/).
