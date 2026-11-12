# Rule files

Provenance: copied from `LossMit_Synthetic_Test_Data/rules` (package v2.1). Originals are kept unchanged in `rules/_package_original/`.
The files in this folder are the enriched schema-2 versions the engine reads (conditions, calc blocks, verification).

**All values are illustrative.** Every file and rule starts as `verification.status = UNVERIFIED`.

## Confirming a value
A person checks the rule or parameter against the primary investor guide, then sets for that rule:
`"verification": {"status": "CONFIRMED", "confirmed_by": "<name>", "confirmed_on": "<date>", "source_ref": "<guide section>"}`.
Outputs report `unverified: true` while any rule or parameter used is not CONFIRMED.
Parameters added from calibration carry `"source": "calibrated_from_development_reference"` in `parameter_sources` and stay UNVERIFIED until confirmed.
