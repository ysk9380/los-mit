"""Helpers for assistant tests: a service where only the assistant runs, and scripted assistant behaviour."""
from loss_mit.graph.agents.config import AgentSpec, AgentsConfig, load_agents_config


def only(*enabled):
    cfg = load_agents_config()
    return AgentsConfig(agents={k: AgentSpec(**{**v.model_dump(), "enabled": k in enabled}) for k, v in cfg.agents.items()})


def policy(answer, tools=(("get_case_summary", {}),)):
    """Call each tool once, then submit `answer` (a dict, or a function of the case id-free tool results)."""
    from tests.fixtures.agent_scripts import results

    def p(messages, names):
        done = results(messages)
        for name, args in tools:
            if name not in done:
                return {"content": "looking it up", "tool_calls": [{"name": name, "args": args}]}
        return {"content": "", "tool_calls": [{"name": "submit_answer", "args": answer(done) if callable(answer) else answer}]}
    return p


def good(kind, ref, text="From the record."):
    return {"answerable": True, "answer": text, "citations": [{"kind": kind, "ref": ref}]}
