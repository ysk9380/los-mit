from loss_mit.rules import get_regx_parameter, load_rule_sets

from .factory import RULES


def test_all_four_files_load_and_report_identity():
    idx = load_rule_sets(RULES, use_cache=False)
    got = {(s.investor, s.version, s.effective_date.isoformat()) for s in idx.sets}
    assert got == {("FNMA", "2026.01", "2026-01-01"), ("FHA", "2025.12", "2025-10-01"),
                   ("FHLMC", "2026.02", "2026-03-01"), ("REGX", "2014-framework", "2014-01-10")}
    for s in idx.sets:
        assert s.verification.status == "UNVERIFIED"
        assert s.rules or s.kind == "regulation"
        assert len({r.rule_id for r in s.rules}) == len(s.rules)


def test_original_package_files_are_untouched():
    from pathlib import Path
    import hashlib
    root = Path(__file__).resolve().parents[2]
    pkg = root.parent / "ProjectSpace" / "LossMit_Synthetic_Test_Data" / "rules"
    if not pkg.exists():
        return
    pairs = {"fnma_rules_v2026.01.json": "fnma_2026.01.json", "fha_rules_v2025.12.json": "fha_2025.12.json",
             "fhlmc_rules_v2026.02.json": "fhlmc_2026.02.json", "regx_1024_41_2014.json": "regx_2014-framework.json"}
    for a, b in pairs.items():
        assert hashlib.sha256((pkg / a).read_bytes()).hexdigest() == \
               hashlib.sha256((root / "rules" / "_package_original" / b).read_bytes()).hexdigest()


def test_reg_x_lookup():
    idx = load_rule_sets(RULES, use_cache=False)
    assert get_regx_parameter("evaluation_calendar_days", "2026-10-15", idx) == 30
