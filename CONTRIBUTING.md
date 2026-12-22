# Contributing to AgentMem

English and Chinese reports are both welcome. For setup questions include the client name, OS and the smallest reproducible example. Replace personal notes with fictional records. Read [SECURITY.md](SECURITY.md) before sending logs.

## Development setup

Use a fork or a topic branch. Install [uv](https://docs.astral.sh/uv/), then run these commands from the checkout.

```sh
uv run --locked agent-mem doctor
uv run --locked python examples/quick_start.py
uv run --locked --extra test python -m pytest -q
uv run --locked --extra test --extra vector python -m pytest -q
uv run --locked python -m agent_mem.memory.benchmark
```

Tests and the example use temporary directories. For manual testing, point AGENT_MEM_HOME at a fresh folder. The optional `uv run --locked --extra vector python scripts/check_vector.py` downloads the default model on first use. It is separate from offline tests.

## Where to make a change

| Area | Entry points | Verify |
| --- | --- | --- |
| Persistence and imports | agent_mem/store.py, agent_mem/ingest.py | Repeat the import, edit a note, change its source, run it again. |
| Retrieval and sharing | agent_mem/memory/memory_recall.py, agent_mem/memory/index.py | Check revisions, deleted facts, access revocation and empty results. |
| MCP and setup | agent_mem/clients.py, agent_mem/mcp_server.py | Exercise a real stdio session from outside the checkout. |
| HTTP and UI | agent_mem/server.py, agent_mem/web/ | Check authentication, narrow screens and conflicting edits. |
| Task routing | agent_mem/core/dispatch.py | Report two tasks out of order and retry the same ID. |

## Pull requests

Include the failure case, the change in behavior and commands you ran. For a data format change, explain how to back up, migrate and roll back. For a UI change, include desktop and mobile screenshots with synthetic content. Keep the English and Chinese entry points aligned. Run `uv run python scripts/check_docs.py` to validate local links and common CLI examples.

The fixed benchmark catches retrieval regressions on a small fixture. Report changes with example queries and ranking differences. A perfect fixture score does not estimate accuracy on real conversations.

## 中文贡献说明

欢迎用中文提交问题或 PR。请用虚构数据复现，注明系统、Python、客户端和预期行为。修改记忆存储时请覆盖重复导入、版本冲突和跨身份隔离。涉及接口或安装方式的改动请同步更新中英文文档。不要提交令牌、真实记忆、聊天记录或生成的本机配置。
