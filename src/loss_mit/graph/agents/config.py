"""Agent configuration (specs 005 and 006). There is no agents-off mode: every agent is always on."""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

from loss_mit.graph.settings import ROOT

AGENTS_CONFIG = ROOT / "config" / "agents.yaml"
OBSERVATION_CONFIG = ROOT / "config" / "observation_codes.yaml"
AGENT_NAMES = ("document", "hardship_income", "options", "assistant")


class AgentSpec(BaseModel):
    model_role: str = "main"
    max_steps: int
    time_limit_s: float
    tools: list[str]
    required_tools: list[str] = []      # tools that must have been called before an answer is accepted (spec 006)


class AgentsConfig(BaseModel):
    agents: dict[str, AgentSpec]

    def spec(self, name: str) -> AgentSpec:
        return self.agents[name]


def load_agents_config(path: Path | None = None) -> AgentsConfig:
    raw = yaml.safe_load((path or AGENTS_CONFIG).read_text())
    cfg = AgentsConfig(agents={k: AgentSpec(**v) for k, v in raw["agents"].items()})
    for name, spec in cfg.agents.items():
        stray = [t for t in spec.required_tools if t not in spec.tools]
        if stray:
            raise ValueError(f"config/agents.yaml: {name} requires tools it may not call: {', '.join(stray)}")
    missing = [n for n in AGENT_NAMES if n not in cfg.agents]
    if missing:
        raise ValueError(f"config/agents.yaml has no entry for: {', '.join(missing)}")
    return cfg


def load_observation_codes(path: Path | None = None) -> dict[str, str]:
    return dict(yaml.safe_load((path or OBSERVATION_CONFIG).read_text())["codes"])
