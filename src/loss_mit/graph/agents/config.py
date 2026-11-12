"""Agent configuration (spec 005, data-model.md). `LOSS_MIT_AGENTS=off` turns every agent off."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel

from loss_mit.graph.settings import ROOT

AGENTS_CONFIG = ROOT / "config" / "agents.yaml"
OBSERVATION_CONFIG = ROOT / "config" / "observation_codes.yaml"
AGENT_NAMES = ("document", "hardship_income", "options", "assistant")


class AgentSpec(BaseModel):
    enabled: bool = True
    model_role: str = "main"
    max_steps: int
    time_limit_s: float
    tools: list[str]


class AgentsConfig(BaseModel):
    agents: dict[str, AgentSpec]
    globally_off: bool = False

    def spec(self, name: str) -> AgentSpec:
        return self.agents[name]

    def enabled(self, name: str) -> bool:
        return not self.globally_off and self.agents[name].enabled


def load_agents_config(path: Path | None = None) -> AgentsConfig:
    raw = yaml.safe_load((path or AGENTS_CONFIG).read_text())
    cfg = AgentsConfig(agents={k: AgentSpec(**v) for k, v in raw["agents"].items()})
    missing = [n for n in AGENT_NAMES if n not in cfg.agents]
    if missing:
        raise ValueError(f"config/agents.yaml has no entry for: {', '.join(missing)}")
    cfg.globally_off = os.environ.get("LOSS_MIT_AGENTS", "").strip().lower() == "off"
    return cfg


def load_observation_codes(path: Path | None = None) -> dict[str, str]:
    return dict(yaml.safe_load((path or OBSERVATION_CONFIG).read_text())["codes"])
