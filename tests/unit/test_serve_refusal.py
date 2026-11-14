"""`python -m loss_mit.serve` refuses to start without a model (spec 006 FR-007)."""
import pytest

from loss_mit.serve import SettingsMissing, check_agents_configured


def test_a_missing_model_setting_is_named(monkeypatch):
    monkeypatch.delenv("LOSS_MIT_MODEL", raising=False)
    monkeypatch.setenv("LOSS_MIT_OLLAMA_URL", "http://localhost:11434")
    with pytest.raises(SettingsMissing, match="LOSS_MIT_MODEL"):
        check_agents_configured()


def test_a_missing_endpoint_is_named(monkeypatch):
    monkeypatch.setenv("LOSS_MIT_MODEL", "qwen2.5:7b")
    monkeypatch.delenv("LOSS_MIT_OLLAMA_URL", raising=False)
    with pytest.raises(SettingsMissing, match="LOSS_MIT_OLLAMA_URL"):
        check_agents_configured()


def test_both_set_passes_and_the_old_off_switch_is_ignored(monkeypatch):
    monkeypatch.setenv("LOSS_MIT_MODEL", "qwen2.5:7b")
    monkeypatch.setenv("LOSS_MIT_OLLAMA_URL", "http://localhost:11434")
    monkeypatch.setenv("LOSS_MIT_AGENTS", "off")
    check_agents_configured()
