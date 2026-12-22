import pytest

from agent_mem.store import Store


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("AGENT_MEM_HOME", str(tmp_path / "workspace"))
    monkeypatch.delenv("AGENT_MEM_VECTOR", raising=False)
    for var in ("AGENT_MEM_USER", "AGENT_MEM_AGENT", "AGENT_MEM_PROJECT"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def store():
    return Store()
