import os
import secrets
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agent_mem.server import create_app
from agent_mem.store import Scope, Store


def test_http_crud_and_auth(store):
    secret = secrets.token_urlsafe()
    c = TestClient(create_app(store, secret))
    assert c.get("/api/status").status_code == 401
    for route in ("/", "/style.css", "/app.js", "/favicon.svg"):
        response = c.get(route)
        assert response.status_code == 200 and secret not in response.text
    c.headers["Authorization"] = "Bearer " + secret
    assert c.post("/api/memories", json={"text": "记录", "owner": "other"}).status_code == 422
    mid = c.post("/api/memories", json={"text": "例会周二", "importance": 8}).json()["id"]
    assert c.get("/api/status").json()["total_facts"] == 1
    assert (
        c.patch("/api/memories/" + mid, json={"text": "例会周三", "revision": 1}).json()["revision"]
        == 2
    )
    assert c.patch("/api/memories/" + mid, json={"text": "过时", "revision": 1}).status_code == 409
    assert len(c.get("/api/memories/" + mid + "/history").json()) == 2
    assert c.get("/api/memories", params={"q": "例会"}).json()[0]["text"] == "例会周三"
    assert c.get("/api/context", params={"topic": "例会", "budget": 1}).json() == {"context": ""}
    assert c.delete("/api/memories/" + mid + "?revision=2").status_code == 200
    assert c.get("/api/memories/" + mid + "/history").status_code == 404


def test_http_dispatch_and_scope(store):
    key = secrets.token_hex()
    client = TestClient(create_app(store, key), headers={"Authorization": "Bearer " + key})
    task = client.post("/api/jobs", json={"task": "案例广告投放"}).json()
    assert (
        client.post(
            "/api/jobs/" + task["task_id"],
            json={"success": True, "quality": 0.8, "notes": "有用经验"},
        ).status_code
        == 200
    )
    assert client.get("/api/jobs").json()[0]["quality"] == 0.8
    other = TestClient(create_app(Store(scope=Scope("other")), key), headers=client.headers)
    for path in ("jobs", "memories"):
        assert not other.get("/api/" + path).json()
    assert not other.get("/api/graph").json()["nodes"]


@pytest.mark.asyncio
async def test_real_stdio(store):
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "agent_mem.mcp_server", "--agent", "helper"],
        env={"AGENT_MEM_HOME": os.environ["AGENT_MEM_HOME"]},
    )
    store.add("未授权私有记录")
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        assert len((await session.list_tools()).tools) == 7

        async def call(tool, **args):
            result = await session.call_tool(tool, args)
            assert not result.isError, result.content
            return result.structuredContent

        assert not (await call("search", query="私有记录"))["result"]
        mid = (await call("remember", text="开会周二"))["id"]
        await call("correct", memory_id=mid, revision=1, text="开会周三")
        assert (await call("search", query="开会"))["result"][0]["text"] == "开会周三"
        assert "周三" in (await call("context", topic="开会"))["result"]
        task = await call("dispatch", task="修复代码")
        assert (await call("report", task_id=task["task_id"], success=True))["ok"]
        await call("forget", memory_id=mid, revision=2)
        assert not (await call("search", query="开会"))["result"]


def test_clean_install_cli(tmp_path):
    def run(module, *args):
        return subprocess.run(
            [sys.executable, "-m", module, *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        ).stdout

    assert "ok" in run(
        "agent_mem.core.hot_cache",
        "write",
        "--agent",
        "main",
        "--channel",
        "webchat",
        "--text",
        "例会",
        "--importance",
        "7",
    )
    assert "例会" in run("agent_mem.core.hot_cache", "query", "--agent", "main")
    assert "ok" in run(
        "agent_mem.core.dispatch_logger", "record", "--to-agent", "ads", "--task", "素材"
    )
    assert "total_facts" in run("agent_mem.core.engine_v2", "--mode", "daily")
    assert "例会" in run("agent_mem.cli", "search", "例会")
