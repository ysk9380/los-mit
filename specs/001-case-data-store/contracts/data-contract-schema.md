# Contract: config/data_contract.yaml

```yaml
version: 1
source_package: LossMit_Synthetic_Test_Data v2.1
reviewed_by: null          # set to a name and date after human review
reviewed_on: null
tables:
  <table_name>:
    destination: inputs | answer_key      # whole-table default
    row_filter: null | "status != 'MISSING'"   # rows excluded from inputs, kept in answer_key
    columns:
      <column_name>:
        class: SUBMITTED | SERVICING_RECORD | DERIVED_ANSWER | AUDIT
        note: free text, why (e.g. "equals ground_truth.expected_hardship_type 220/220")
```

## Classes
- **SUBMITTED**: what the borrower gave (form fields, document content). Inputs.
- **SERVICING_RECORD**: facts the servicer already holds. Inputs.
- **DERIVED_ANSWER**: a result the system should compute or an expected outcome. Answer key only.
- **AUDIT**: log and event data. Answer key only for this spec.

## Loader gate
1. Every `table.column` in `_data_dictionary.csv` and every CSV header is present exactly once.
2. No unknown table or column.
3. `reviewed_by` set, or the loader warns (strict mode in CI fails).
4. A `DERIVED_ANSWER` or `AUDIT` column can never be placed in `inputs` (validator error).
