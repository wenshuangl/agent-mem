# AgentMem

[简体中文](README.zh.md) · [Client setup](docs/clients.md) · [API and storage](docs/reference.md) · [MIT](LICENSE)

Local memory for AI agents. Save a decision in one client, retrieve it in another and correct it without leaving the old answer in search results. AgentMem runs on your computer with SQLite and exposes MCP tools, an HTTP API, a Python library and a browser console.

## Start from a checkout

Install [uv](https://docs.astral.sh/uv/) and Git. In a v1 checkout, run:

```sh
git clone https://github.com/wenshuangl/agent-mem.git
cd agent-mem
uv run agent-mem doctor
```

The first run installs dependencies. The check starts a real MCP process and exercises write, correction, search and deletion in a temporary database. No model key is needed.

**Pick one client.** With its CLI installed, run one of these commands to register a user-level server. Existing entries named `agent-mem` are left alone.

```sh
uv run agent-mem connect codex
uv run agent-mem connect claude
```

For Cursor, Claude Desktop, Gemini CLI, Copilot, VS Code or OpenCode, use [the configuration generator](docs/clients.md). Keep the checkout and its virtual environment in place. Reload the client and enable the tools when prompted. The client launches the stdio process. No background daemon is required.

By default, clients share `default / default / main` across projects on this computer. For separate contexts, set the user, project and agent **before** the command. Use `--read-only` to expose only search and context.

```sh
uv run agent-mem --user me --project demo --agent reviewer config cursor --read-only
```

## Verify it in two chats

1. Ask “Use AgentMem to remember that the demo meeting is on Tuesday, importance 8.”
2. Start a new chat in the same scope. Ask “Use AgentMem to find the demo meeting day and cite the source.”
3. Ask “Correct that memory to Wednesday.” Search again and check the revision in the console.

MCP gives the model tools. The client decides when to call them. Add the [optional instructions](SKILL.md) to your client's rules for more consistent use. Recalled text can enter a client's model context. Avoid storing secrets.

## Inspect your memories

```sh
uv run agent-mem serve --open
```

The local UI and HTTP API bind to loopback. Without `--open`, the terminal shows the path to a private token file. Stop the server with Ctrl+C.

![AgentMem local memory console](docs/console.png)

## What is included

- Scope-aware SQLite storage, explicit sharing, version history, expiry and incremental Markdown imports.
- Chinese and English keyword retrieval with FTS5, BM25, entity links and recency. Optional Chroma vectors use a local ONNX model.
- Task IDs, per-intent routing and feedback. Routing recommends a worker. Your application controls execution.
- Python 3.10+ with SQLite FTS5. For a Python environment without uv, install with `python -m pip install .`, then use `agent-mem` directly.

See [the reference](docs/reference.md) for the seven tools, optional dependencies, import behavior, HTTP examples, testing and local trust boundaries.
