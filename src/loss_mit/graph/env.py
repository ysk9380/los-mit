"""Everything a node may touch, passed in once: store, logs, settings, models. Nodes get nothing else."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from loss_mit.audit.log import AuditLog, dumps
from loss_mit.workflow.store import WorkflowStore

from . import settings as S
from .agents.config import AgentsConfig, load_agents_config


@dataclass
class Env:
    store: WorkflowStore
    log: AuditLog
    settings: S.Settings = field(default_factory=S.load_settings)
    model: Any = None            # main model, used by the agents (None: a case stops with MODEL_UNAVAILABLE)
    checker_model: Any = None    # a different model for the independent checker
    source_log: AuditLog | None = None   # set in replay mode
    patterns: list[str] = field(default_factory=S.load_patterns)
    hardship: S.HardshipConfig = field(default_factory=S.load_hardship_config)
    required: S.RequiredDocs = field(default_factory=S.load_required_docs)
    agents: AgentsConfig = field(default_factory=load_agents_config)
    tools: Any = None            # McpToolClient (live) or ReplayTools (replay); None = no tool server configured

    def agent_model(self, agent: str):
        """The tool-calling model for an agent, or None when none is attached or it cannot call tools. None stops the case at
        that step with MODEL_UNAVAILABLE (spec 006): there is no standard path to fall back to."""
        m = self.checker_model if self.agents.spec(agent).model_role == "checker" else self.model
        return m if m is not None and hasattr(m, "bind_tools") else None


def compute_digest(store: WorkflowStore, case_id: str) -> str:
    """Hash of everything a draft is built from that can change after it is built (documents, plan choices)."""
    docs = [{k: v for k, v in d.items() if k not in ("uploaded_at", "extracted_fields_json")}
            for d in store.documents(case_id)]
    run = store.get_run(case_id)
    return hashlib.sha256(dumps({"docs": docs, "plan": run["plan_choices"] if run else {}}).encode()).hexdigest()
