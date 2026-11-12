import pytest

from loss_mit.graph.llm import FakeModel


@pytest.fixture()
def fake_model():
    return FakeModel()
