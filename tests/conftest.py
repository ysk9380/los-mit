import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source"
CONTRACT = ROOT / "config" / "data_contract.yaml"


@pytest.fixture(scope="session")
def source():
    return SOURCE


@pytest.fixture(scope="session")
def contract_path():
    return CONTRACT


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Build once per test session into a temp folder (never touches data/built)."""
    from loss_mit.data.loader import build

    out = tmp_path_factory.mktemp("built")
    manifest = build(SOURCE, out, CONTRACT)
    return out, manifest


@pytest.fixture()
def built_env(built, monkeypatch):
    out, _ = built
    monkeypatch.setenv("LOSS_MIT_BUILT_DIR", str(out))
    monkeypatch.setenv("LOSS_MIT_EVALUATION_MODE", "off")
    return out


@pytest.fixture()
def source_copy(tmp_path):
    dst = tmp_path / "src"
    shutil.copytree(SOURCE, dst)
    for p in dst.iterdir():
        p.chmod(0o644)
    return dst


@pytest.fixture()
def wf(built_env, tmp_path, monkeypatch):
    """A fresh service over temp workflow, checkpoint and audit files. Deterministic path (no model)."""
    monkeypatch.setenv("LOSS_MIT_WORKFLOW_DIR", str(tmp_path / "wf"))
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from tests.fixtures.agents_env import make_env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    env = make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()))
    svc = CaseWorkflowService(env, str(S.checkpoint_db_path()))
    yield svc
    svc.close()




@pytest.fixture(scope="session")
def clean_case_id():
    from tests.fixtures.cases import clean_dev_cases
    ids = clean_dev_cases(1)
    assert ids, "no clean development case found"
    return ids[0]


def _find_case(built, tmp_path_factory, want_outcome=None, want_flag_kind=None, limit=160):
    """Scan development cases in an isolated environment and return the first whose draft or findings match.
    Chosen by running the workflow (never by reading the answer key)."""
    import csv
    import os

    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from tests.fixtures.agents_env import make_env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore

    out, _ = built
    old = {k: os.environ.get(k) for k in ("LOSS_MIT_BUILT_DIR", "LOSS_MIT_WORKFLOW_DIR", "LOSS_MIT_EVALUATION_MODE")}
    os.environ.update(LOSS_MIT_BUILT_DIR=str(out), LOSS_MIT_EVALUATION_MODE="off",
                      LOSS_MIT_WORKFLOW_DIR=str(tmp_path_factory.mktemp("scan")))
    try:
        env = make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()))
        svc = CaseWorkflowService(env, str(S.checkpoint_db_path()))
        ids = [r["case_id"] for r in csv.DictReader(open(ROOT / "data" / "source" / "cases.csv"))
               if r["dataset_split"] == "DEVELOPMENT"][:limit]
        for cid in ids:
            svc.submit(cid)
            if svc.get(cid)["status"] == "AWAITING_DOCUMENTS":
                svc.resume(cid, "scan-clerk", True)
            g = svc.get(cid)
            if want_outcome and g["draft"] and g["draft"]["outcome"] == want_outcome:
                return cid
            if want_flag_kind and any(f["kind"] == want_flag_kind for f in g["findings"]):
                return cid
        svc.close()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    raise AssertionError(f"no development case with {want_outcome or want_flag_kind}")


@pytest.fixture(scope="session")
def denial_case_id(built, tmp_path_factory):
    return _find_case(built, tmp_path_factory, want_outcome="NO_RETENTION_OPTION")


@pytest.fixture(scope="session")
def ack_case_id(built, tmp_path_factory):
    return _find_case(built, tmp_path_factory, want_flag_kind="INCOME_DISCREPANCY")


@pytest.fixture(scope="session")
def incomplete_case_id(built, tmp_path_factory):
    return _find_case(built, tmp_path_factory, want_outcome="CANNOT_DECIDE")


@pytest.fixture()
def wf_model(built_env, tmp_path, monkeypatch):
    """Like `wf` but with the real local model attached; skipped when Ollama is not reachable."""
    import os
    from loss_mit.graph import llm
    url = os.environ.get("LOSS_MIT_OLLAMA_URL", "http://localhost:11434")
    monkeypatch.setenv("LOSS_MIT_OLLAMA_URL", url)
    monkeypatch.setenv("LOSS_MIT_MODEL", os.environ.get("LOSS_MIT_MODEL", "qwen2.5:7b"))
    monkeypatch.setenv("LOSS_MIT_CHECKER_MODEL", os.environ.get("LOSS_MIT_CHECKER_MODEL", "llama3.2"))
    if not llm.model_available():
        pytest.skip("Ollama is not reachable")
    monkeypatch.setenv("LOSS_MIT_WORKFLOW_DIR", str(tmp_path / "wf"))
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from tests.fixtures.agents_env import make_env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    env = make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()),
              model=llm.get_model("main"), checker_model=llm.get_model("checker"))
    svc = CaseWorkflowService(env, str(S.checkpoint_db_path()))
    yield svc
    svc.close()


@pytest.fixture(scope="session")
def overdue_case_id(built, tmp_path_factory):
    return _find_case(built, tmp_path_factory, want_flag_kind="OVERDUE_DEADLINE")


@pytest.fixture(scope="session")
def protected_case_id(built, tmp_path_factory):
    """A development case whose compliance clock protects it from foreclosure (a complete application at least 37
    days before a scheduled sale)."""
    import os
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from tests.fixtures.agents_env import make_env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    out, _ = built
    old = {k: os.environ.get(k) for k in ("LOSS_MIT_BUILT_DIR", "LOSS_MIT_WORKFLOW_DIR", "LOSS_MIT_EVALUATION_MODE")}
    os.environ.update(LOSS_MIT_BUILT_DIR=str(out), LOSS_MIT_EVALUATION_MODE="off",
                      LOSS_MIT_WORKFLOW_DIR=str(tmp_path_factory.mktemp("scanp")))
    try:
        svc = CaseWorkflowService(make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path())),
                                  str(S.checkpoint_db_path()))
        import csv
        for r in csv.DictReader(open(ROOT / "data" / "source" / "compliance_clock.csv")):
            if r["foreclosure_sale_date"]:
                cid = r["case_id"]
                try:
                    svc.submit(cid)
                except Exception:
                    continue  # a held-out id looks unknown and is skipped
                if any(d["blocks"] for d in svc.get(cid)["deadlines"]):
                    svc.close()
                    return cid
        svc.close()
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    raise AssertionError("no protected development case found")


def _kind_case(kind):
    @pytest.fixture(scope="session")
    def fx(built, tmp_path_factory):
        return _find_case(built, tmp_path_factory, want_flag_kind=kind)
    return fx


stale_case_id = _kind_case("STALE")
illegible_case_id = _kind_case("ILLEGIBLE")
conflict_case_id = _kind_case("CONFLICT")


def _find_where(built, tmp_path_factory, predicate, label, count=1, exclude=()):
    """First development case (found by running the workflow, never from the key) whose detail satisfies `predicate`."""
    import csv
    import os

    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from tests.fixtures.agents_env import make_env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore

    out, _ = built
    old = {k: os.environ.get(k) for k in ("LOSS_MIT_BUILT_DIR", "LOSS_MIT_WORKFLOW_DIR", "LOSS_MIT_EVALUATION_MODE")}
    os.environ.update(LOSS_MIT_BUILT_DIR=str(out), LOSS_MIT_EVALUATION_MODE="off",
                      LOSS_MIT_WORKFLOW_DIR=str(tmp_path_factory.mktemp("scanw")))
    svc = None
    try:
        svc = CaseWorkflowService(make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path())),
                                  str(S.checkpoint_db_path()))
        found = []
        for r in csv.DictReader(open(ROOT / "data" / "source" / "cases.csv")):
            if r["dataset_split"] != "DEVELOPMENT" or r["case_id"] in exclude:
                continue
            svc.submit(r["case_id"])
            if svc.get(r["case_id"])["status"] != "AWAITING_REVIEW":
                continue
            if predicate(svc.get(r["case_id"])):
                found.append(r["case_id"])
                if len(found) == count:
                    return found[0] if count == 1 else found
    finally:
        if svc:
            svc.close()
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    raise AssertionError(f"no development case: {label}")


@pytest.fixture(scope="session")
def edit_and_reject_ids(built, tmp_path_factory):
    """Two distinct cases (neither is the first clean case) awaiting review with no open flags, recommended, and at least
    two eligible options: one to edit, one to reject."""
    return _find_where(built, tmp_path_factory, lambda g: g["draft"]["outcome"] == "RECOMMENDED"
                       and len(g["draft"]["detail"].get("eligible_options") or []) >= 2
                       and not any(f["requires_ack"] for f in g["findings"]), "two recommended cases with two eligible options",
                       count=2, exclude=("LM-2026-00001",))


@pytest.fixture()
def make_service(built_env, tmp_path, monkeypatch):
    """Build workflow services (each over its own state folder) with a chosen agent model attached."""
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import settings as S
    from tests.fixtures.agents_env import make_env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    made = []

    def make(model=None, checker_model=None, tag=None, agents=None, **env_kw):
        monkeypatch.setenv("LOSS_MIT_WORKFLOW_DIR", str(tmp_path / (tag or f"svc{len(made)}")))
        extra = {"agents": agents} if agents is not None else {}
        env = make_env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()), model=model, checker_model=checker_model, **extra, **env_kw)
        svc = CaseWorkflowService(env, str(S.checkpoint_db_path()))
        made.append(svc)
        return svc
    yield make
    for s in made:
        s.close()
