"""使用临时数据和真实 stdio 子进程验证安装，不访问用户的记忆。"""

import sqlite3
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agent_mem import __version__
from agent_mem.clients import launch
from agent_mem.store import Scope


async def check():
    with TemporaryDirectory(prefix="agent-mem-smoke-") as directory:
        command, args = launch(Scope(), directory=directory)
        server = StdioServerParameters(
            command=command,
            args=args,
            cwd=directory,
            env={"AGENT_MEM_HOME": directory, "AGENT_MEM_VECTOR": "0"},
        )
        async with stdio_client(server) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = sorted(tool.name for tool in (await client.list_tools()).tools)

            async def call(tool, **args):
                result = await client.call_tool(tool, args)
                if result.isError or result.structuredContent is None:
                    raise RuntimeError(f"{tool} 自检失败")
                return result.structuredContent

            mid = (await call("remember", text="MCP smoke test"))["id"]
            await call("correct", memory_id=mid, revision=1, text="MCP smoke verified")
            hits = (await call("search", query="verified"))["result"]
            if len(hits) != 1 or hits[0]["id"] != mid or hits[0]["revision"] != 2:
                raise RuntimeError("版本检查失败")
            await call("forget", memory_id=mid, revision=2)
            if (await call("search", query="verified"))["result"]:
                raise RuntimeError("删除后仍可检索")
        return {
            "ok": True,
            "version": __version__,
            "python": sys.version.split()[0],
            "sqlite": sqlite3.sqlite_version,
            "tools": tools,
        }
