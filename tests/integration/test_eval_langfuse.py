"""Spec 007 US1: the evaluation script (contracts/eval-cli.md), against a fake client and scripted agents.

No workbench and no model: the fake records what would be sent. Checks: the dataset is exactly the six development
sample cases; a held-out id in the sample refuses the load; evaluation mode refuses before any client call; a reused
label refuses; the scores sent equal the scorers applied to the stored records (SC-005)."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import eval_langfuse as E  # noqa: E402

from loss_mit import tracing  # noqa: E402
from loss_mit.evaluation.scorers import load_config, score_case  # noqa: E402
from loss_mit.graph.llm import FakeAgentModel  # noqa: E402
from tests.fixtures import agent_scripts as A  # noqa: E402


class FakeDataset:
    def __init__(self, client, name):
        self.client, self.name, self.id = client, name, f"ds-{name}"

    @property
    def items(self):
        return [SimpleNamespace(**it) for it in self.client.items.get(self.name, [])]



class FakeRunner:
    def run_experiment(self, *, name, run_name, data, task, evaluators, max_concurrency, metadata, description=None):
        assert max_concurrency == 1
        self.runs.append({"name": run_name, "dataset_id": f"ds-{name}", "metadata": metadata})
        results = []
        for it in data:
            out = task(item=it)
            evs = []
            for ev in evaluators:
                evs += ev(input=it.input, output=out, expected_output=it.expected_output, metadata=it.metadata)
            self.scores.append(((it.input or {})["case_id"], evs))
            results.append(SimpleNamespace(evaluations=evs))
        return SimpleNamespace(item_results=results, dataset_run_url=None)


class FakeClient(FakeRunner):
    def __init__(self):
        self.datasets, self.items, self.runs, self.scores, self.calls = {}, {}, [], [], 0
        self.api = SimpleNamespace(experiments=SimpleNamespace(list=self._list_runs))

    def _list_runs(self, *, dataset_id, **_):
        return SimpleNamespace(data=[r for r in self.runs if r["dataset_id"] == dataset_id], meta=None)

    def auth_check(self):
        self.calls += 1
        return True

    def get_dataset(self, name):
        if name not in self.datasets:
            raise LookupError(name)
        return FakeDataset(self, name)

    def create_dataset(self, *, name, **_):
        self.datasets[name] = True

    def create_dataset_item(self, *, dataset_name, id, input, expected_output, metadata):
        lst = self.items.setdefault(dataset_name, [])
        lst[:] = [x for x in lst if x["id"] != id] + [{"id": id, "input": input, "expected_output": expected_output,
                                                       "metadata": metadata}]

    def get_current_trace_id(self):
        return "0" * 32

    def get_current_observation_id(self):
        return "0" * 16

    def flush(self):
        pass


@pytest.fixture()
def cfg():
    return load_config()


def test_the_dataset_is_exactly_the_six_development_sample_cases(built_env, cfg):
    fc = FakeClient()
    assert E.cmd_dataset(fc, cfg) == 0
    (name,) = fc.datasets
    ids = sorted(it["input"]["case_id"] for it in fc.items[name])
    assert ids == sorted(cfg["sample_cases"]) and len(ids) == 6
    E.cmd_dataset(fc, cfg)                                                       # loading twice adds nothing
    assert len(fc.items[name]) == 6
    assert all(set(it["expected_output"]) == {"expected_decision", "expected_option", "expected_post_workout_piti",
                                              "expected_post_workout_pi", "terms_tolerance_usd", "expected_flags",
                                              "scenario_code"} for it in fc.items[name])


def test_a_held_out_id_in_the_sample_refuses_the_load(built_env, built, cfg):
    import sqlite3
    out, _ = built
    held = sqlite3.connect(out / "answer_key.db").execute(
        "select case_id from ground_truth where dataset_split='HOLDOUT' limit 1").fetchone()[0]
    fc = FakeClient()
    with pytest.raises(SystemExit) as e:
        E.cmd_dataset(fc, {**cfg, "sample_cases": cfg["sample_cases"][:1] + [held]})
    assert e.value.code == 2 and not fc.items


def test_evaluation_mode_refuses_every_command_before_any_client_call(monkeypatch):
    monkeypatch.setenv("LOSS_MIT_EVALUATION_MODE", "on")
    monkeypatch.setenv("LOSS_MIT_ENV_FILE", "/nonexistent")
    made = []
    monkeypatch.setattr(E, "make_client", lambda: made.append(1))
    for cmd in (["dataset"], ["run", "--label", "x"], ["status"]):
        with pytest.raises(SystemExit) as e:
            E.main(cmd)
        assert e.value.code == 2
    assert not made


def test_a_reused_label_or_a_bad_label_is_refused(built_env, cfg, make_service, monkeypatch):
    monkeypatch.setenv("LOSS_MIT_TRACING", "off")
    fc = FakeClient()
    E.cmd_dataset(fc, cfg)
    name = next(iter(fc.datasets))
    fc.runs.append({"name": "baseline", "dataset_id": f"ds-{name}", "metadata": {}})
    for label in ("baseline", "bad label!", ""):
        with pytest.raises(SystemExit) as e:
            E.cmd_run(fc, cfg, label, None, service_factory=lambda: pytest.fail("must refuse first"), model_check=lambda: True)
        assert e.value.code == 2


def test_the_scores_sent_equal_the_scorers_on_the_stored_records(built_env, cfg, make_service, monkeypatch):
    monkeypatch.delenv("LOSS_MIT_LANGFUSE_PUBLIC_KEY", raising=False)           # tracing stays a no-op in this test
    fc = FakeClient()
    E.cmd_dataset(fc, cfg)
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    picked = ["LM-2026-00001", "LM-2026-00111"]
    try:
        rc = E.cmd_run(fc, cfg, "scripted-check", picked, service_factory=lambda: svc, model_check=lambda: True)
    finally:
        tracing.reset()
    assert rc == 0 and [c for c, _ in fc.scores] == picked
    name = next(iter(fc.datasets))
    expected = {it["input"]["case_id"]: it["expected_output"] for it in fc.items[name]}
    for cid, evs in fc.scores:
        want = score_case(svc.get(cid), {**expected[cid], "case_id": cid}, cfg["flag_map"])
        assert [(e.name, e.value) for e in evs] == [(s.name, s.value) for s in want]
        sent = {e.name: e.value for e in evs}
        assert sent["outcome_match"] is True and sent["findings_match"] is True
    assert fc.runs[-1]["name"] == "scripted-check" and fc.runs[-1]["metadata"]["label"] == "scripted-check"
