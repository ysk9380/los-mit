"""The .env reader used by `python -m loss_mit.serve`."""
import pytest

from loss_mit.serve import load_env_file, parse_env_file


def test_parses_values_comments_and_quotes():
    text = '# comment\n\nA=1\nB = two words \nC="quoted value"\nD=\nE=a=b\n'
    assert parse_env_file(text) == {"A": "1", "B": "two words", "C": "quoted value", "D": "", "E": "a=b"}


def test_a_line_without_equals_is_an_error_naming_the_line():
    with pytest.raises(ValueError, match="line 2"):
        parse_env_file("A=1\nnonsense\n")


def test_the_real_environment_wins_over_the_file(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("LM_T_ONE=from-file\nLM_T_TWO=from-file\n")
    monkeypatch.setenv("LM_T_ONE", "from-shell")
    monkeypatch.delenv("LM_T_TWO", raising=False)
    set_now = load_env_file(f)
    import os
    assert os.environ["LM_T_ONE"] == "from-shell" and os.environ["LM_T_TWO"] == "from-file" and set_now == ["LM_T_TWO"]
    monkeypatch.delenv("LM_T_TWO")


def test_inline_comment_after_an_unquoted_value_is_dropped():
    text = "A=claude-sonnet-5-5        # or claude-haiku-5-5\nB=\"a # b\"\nC=x#y\nD=   # nothing\n"
    assert parse_env_file(text) == {"A": "claude-sonnet-5-5", "B": "a # b", "C": "x#y", "D": ""}
