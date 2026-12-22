import json
import subprocess
import sys

import pytest

from agent_mem.clients import CLIENTS, config, connect
from agent_mem.core.dispatch import Dispatcher
from agent_mem.mcp_server import build
from agent_mem.memory.benchmark import run
from agent_mem.store import Scope


@pytest.mark.parametrize("client", CLIENTS)
def test_config(client, store):
    scope = Scope("helper", "alice", "demo")
    rendered = config(client, scope, True)
    if client == "codex":
        if sys.version_info >= (3, 11):
            import tomllib

            entry = tomllib.loads(rendered)["mcp_servers"]["agent-mem"]
        else:
            assert rendered.startswith("[mcp_servers.agent-mem]")
            return
    else:
        data = json.loads(rendered)
        if client == "opencode":
            command = data["mcp"]["agent-mem"]["command"]
            entry = {"command": command[0], "args": command[1:]}
        else:
            entry = data["servers" if client == "vscode" else "mcpServers"]["agent-mem"]
    assert entry["command"] == sys.executable
    assert entry["args"] == [
        "-m",
        "agent_mem.mcp_server",
        "--home",
        str(store.root),
        "--agent",
        "helper",
        "--user",
        "alice",
        "--project",
        "demo",
        "--read-only",
    ]
    assert not store.rows()


@pytest.mark.asyncio
async def test_read_only(store):
    store.add("私有笔记")
    server = build(store, True)
    assert {tool.name for tool in await server.list_tools()} == {"search", "context"}
    await server.call_tool("search", {"query": "笔记"})
    assert store.rows()[0]["accesses"] == 0


@pytest.mark.parametrize("client", ["codex", "claude"])
def test_setup_no_overwrite(client, monkeypatch):
    cmds = []
    monkeypatch.setattr("shutil.which", lambda cmd: cmd)

    def run_cmd(cmd, **kwargs):
        cmds.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr("subprocess.run", run_cmd)
    with pytest.raises(SystemExit):
        connect(client, Scope())
    assert cmds == [[client, "mcp", "get", "agent-mem"]]


def test_doctor_outside_repo(tmp_path, store):
    result = subprocess.run(
        [sys.executable, "-m", "agent_mem.cli", "doctor"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    assert json.loads(result.stdout)["ok"]
    assert not store.rows()


def test_benchmark():
    r = run()
    assert r["top1"] >= 0.8 and r["recall_at_3"] >= 0.9
    assert r["stale_hits"] == r["cross_agent_hits"] == r["expired_hits"] == 0


def test_custom_routes(store):
    (store.base / "routes.json").write_text(
        json.dumps({"support": {"kw": ["help"], "agents": ["agent-x"]}})
    )
    assert Dispatcher(store=store).check("Help me")["agent"] == "agent-x"


def test_export_only_current_owner(store, tmp_path):
    from agent_mem.store import Store

    mid = store.add("原文")
    store.correct(mid, "已更新")
    Store(scope=Scope("other")).add("其他人的记录")
    path = tmp_path / "report.md"
    cmd = [sys.executable, "-m", "agent_mem.cli", "export", str(path)]
    subprocess.run(cmd, check=True)
    out = path.read_text(encoding="utf8")
    assert "已更新" in out and "原文" not in out and "其他人的记录" not in out
    assert subprocess.run(cmd, check=False).returncode != 0


@pytest.mark.asyncio
async def test_generated_config_uses_selected_directory_when_client_env_changes(store, tmp_path):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    store.add("selected workspace")
    entry = json.loads(config("generic", Scope(), True))["mcpServers"]["agent-mem"]
    other = tmp_path / "different home"
    server = StdioServerParameters(**entry, cwd=tmp_path, env={"AGENT_MEM_HOME": str(other)})
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        result = await session.call_tool("search", {"query": "selected"})
        assert result.structuredContent["result"][0]["text"] == "selected workspace"
        assert not other.exists()
