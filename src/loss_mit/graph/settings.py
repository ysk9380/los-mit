"""Workflow settings. Sets telemetry-off env vars BEFORE any LangChain import. Values come from config files."""
from __future__ import annotations

import os

for _k in ("LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGCHAIN_TRACING", "LANGSMITH_TRACING_V2"):
    os.environ[_k] = "false"
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")

from datetime import date  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Optional  # noqa: E402

import yaml  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from loss_mit import config  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW_CONFIG = ROOT / "config" / "workflow.yaml"
PATTERNS_CONFIG = ROOT / "config" / "instruction_patterns.yaml"
HARDSHIP_CONFIG = ROOT / "config" / "hardship_codes.yaml"
REQUIRED_DOCS_CONFIG = ROOT / "config" / "required_documents.yaml"
LETTER_DIR = ROOT / "config" / "letters"
RULES_DIR = ROOT / "rules"


class ConflictPair(BaseModel):
    name: str
    kind: str = "exact"
    sources: list[list[str]]
    tolerance_pct: float = 0.0


class Settings(BaseModel):
    reviewed_by: Optional[str] = None
    reviewed_on: Optional[str] = None
    stale_days: int
    ocr_min_confidence: float
    income_tolerance_pct: float
    pause_on_missing_documents: bool
    use_model_instruction_check: bool
    conflict_pairs: list[ConflictPair]
    income_fields: dict[str, str]
    as_of_date: date
    due_soon_days: int
    reserved_reviewer_names: list[str]
    env: dict[str, str]


class SettingsError(RuntimeError):
    pass


def load_settings(path: Path | None = None) -> Settings:
    p = path or WORKFLOW_CONFIG
    try:
        return Settings(**yaml.safe_load(p.read_text()))
    except Exception as e:  # missing value or bad file: say which
        raise SettingsError(f"cannot load workflow settings from {p}: {e}") from e


def workflow_dir() -> Path:
    return Path(os.environ.get("LOSS_MIT_WORKFLOW_DIR") or config.built_dir())


def workflow_db_path() -> Path:
    return workflow_dir() / "workflow.db"


def checkpoint_db_path() -> Path:
    return workflow_dir() / "checkpoints.db"


def audit_db_path() -> Path:
    return workflow_dir() / "audit.db"


def load_patterns(path: Path | None = None) -> list[str]:
    return list(yaml.safe_load((path or PATTERNS_CONFIG).read_text())["patterns"])


class HardshipConfig(BaseModel):
    imminent_default_max_dpd: int
    imminent_default_classes: list[str]
    codes: dict[str, str]
    letter_enum: list[str]


def load_hardship_config(path: Path | None = None) -> HardshipConfig:
    return HardshipConfig(**yaml.safe_load((path or HARDSHIP_CONFIG).read_text()))


class RequiredDocs(BaseModel):
    always: list[str]
    per_income_source_document: bool = True
    with_document: dict[str, list[str]] = {}
    by_hardship_code: dict[str, list[str]] = {}


def load_required_docs(path: Path | None = None) -> RequiredDocs:
    d = yaml.safe_load((path or REQUIRED_DOCS_CONFIG).read_text())
    return RequiredDocs(**{k: v for k, v in d.items() if k not in ("reviewed_by", "reviewed_on")})
