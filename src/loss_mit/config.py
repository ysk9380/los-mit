"""Runtime configuration. Deliberately has NO path to answer_key.db."""
from __future__ import annotations

import os
from pathlib import Path

DEFAULT_BUILT_DIR = Path("data/built")


def built_dir() -> Path:
    return Path(os.environ.get("LOSS_MIT_BUILT_DIR", DEFAULT_BUILT_DIR))


def case_inputs_path() -> Path:
    return built_dir() / "case_inputs.db"


def access_log_path() -> Path:
    return built_dir() / "access_log.db"


def evaluation_mode() -> bool:
    """Evaluation mode is process configuration only. Set by the scoring script."""
    return os.environ.get("LOSS_MIT_EVALUATION_MODE", "off").lower() == "on"
