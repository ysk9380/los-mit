import os

from loss_mit.graph import settings as S


def test_tracing_env_off():
    for k in ("LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING"):
        assert os.environ[k] == "false"


def test_settings_load_and_missing_value_error(tmp_path):
    s = S.load_settings()
    assert s.stale_days == 90 and 0 < s.ocr_min_confidence < 1
    bad = tmp_path / "w.yaml"
    bad.write_text("stale_days: 90\n")
    import pytest
    with pytest.raises(S.SettingsError):
        S.load_settings(bad)


def test_no_outbound_connection_during_a_fake_model_run(wf, clean_case_id, monkeypatch):
    """Nothing in a deterministic run opens a network connection (Ollama is not used, so none is allowed)."""
    import socket
    opened = []
    real = socket.create_connection

    def spy(*a, **k):
        opened.append(a)
        return real(*a, **k)
    monkeypatch.setattr(socket, "create_connection", spy)
    wf.submit(clean_case_id)
    assert opened == []
