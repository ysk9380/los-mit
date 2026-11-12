# Contract: Loader command

```text
python -m loss_mit.data.load --source <canonical/csv folder> [--out data/built] [--strict]
```

| Exit | Meaning |
|---|---|
| 0 | built; manifest written |
| 2 | contract gate failed (names the columns) |
| 3 | source validation failed (missing file/column, counts, splits, foreign keys) |

- Builds into temp files and renames atomically. On failure `data/built` is unchanged.
- Prints a report: rows per table per database, split counts, excluded MISSING documents, manifest path.
- `manifest.json`: source file SHA-256, built file SHA-256, row counts, contract version. No timestamps, so identical input gives an identical manifest.
- Never writes into the source folder. `data/source` copy is made read-only.
