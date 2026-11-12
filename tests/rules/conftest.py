from pathlib import Path

import pytest

from loss_mit.rules import load_rule_sets

from .factory import RULES
from .support import repo


@pytest.fixture(scope="session")
def idx():
    return load_rule_sets(RULES, use_cache=False)


@pytest.fixture()
def answers(built, tmp_path):
    out, _ = built
    r = repo(out, tmp_path / "log.db")
    yield r
    r.close()


@pytest.fixture()
def snap(built_env):
    from loss_mit.data.reads import get_case_snapshot
    return get_case_snapshot
