# AgentMem

[![Python CI](https://github.com/wenshuangl/agent-mem/actions/workflows/python-ci.yml/badge.svg?branch=main)](https://github.com/wenshuangl/agent-mem/actions/workflows/python-ci.yml)
[简体中文](README.zh.md) · [MCP clients](docs/clients.md) · [API](docs/api.md) · [Upgrade from v0.2](docs/migration.md) · [MIT](LICENSE)

**Local memory your agents can share, correct and forget.** Record a project decision in one chat and retrieve it in another. A correction creates a new revision, takes the old text out of search and revokes access to the previous revision.

AgentMem runs on your machine. The default search uses SQLite FTS5 and BM25 with Chinese and English text. No embedding download, model key or background service is required for the default MCP setup.

## Try it before connecting an agent

Install [uv](https://docs.astral.sh/uv/) and Git. You can also [download the source ZIP](https://github.com/wenshuangl/agent-mem/archive/refs/heads/main.zip), unpack it and run the last two commands inside the extracted folder.

```sh
git clone https://github.com/wenshuangl/agent-mem.git
cd agent-mem
uv run agent-mem doctor
uv run python examples/quick_start.py
```

The first run installs dependencies. Look for `"ok": true` and seven tools. The example shares an API decision, corrects it and checks that the old share stops working. Both commands use disposable databases.

## Connect a client

With the corresponding CLI installed, **choose one command**. Each registers a user-level server called `agent-mem` and leaves an existing entry untouched.

| Client | Run from the checkout |
| --- | --- |
| Codex | `uv run agent-mem connect codex` |
| Claude Code | `uv run agent-mem connect claude` |
| Cursor, Gemini CLI, Claude Desktop, Copilot, VS Code, OpenCode | [Generate a local configuration](docs/clients.md) |
| Python or any HTTP client | [Use the library or the loopback API](docs/api.md) |

Keep the checkout and its virtual environment in place. Reload the client and enable the tools. Your client starts the MCP process over stdio. It decides when to call tools. For more consistent use, add the [suggested instructions](SKILL.md) to your client rules.

> [!IMPORTANT]
> The default identity is `default / default / main` across **all folders**. Clients using the same data directory and identity share access. For project isolation, generate a project-specific entry before connecting. For example, `uv run agent-mem --project demo --agent reviewer config cursor --read-only` exposes only search and context.

### Check continuity in two chats

1. Ask “Use AgentMem to remember that the demo meeting is on Tuesday, importance 8.”
2. Start a fresh chat in the same scope. Ask “Search AgentMem for the demo meeting. What day is it? Show the source.”
3. Ask “Correct that memory to Wednesday.” Verify the client called `correct` with the existing ID. A search should return Wednesday. The owner can still inspect the Tuesday revision.

## Open the local console

```sh
uv run agent-mem serve --open
```

Search, edit, inspect history and delete records. The server listens on loopback. Without `--open`, the terminal prints the path of the access token file. Stop with Ctrl+C.

![Local console showing scoped memory entries, sources and revisions](docs/console.png)

## Choose a workflow

| Goal | Guide |
| --- | --- |
| Bring over Markdown notes or v0.2 HOT files | [Preview, import and rollback](docs/migration.md) |
| Understand retention, sharing and optional vector search | [Storage and API](docs/api.md) |
| Recommend a worker and record the outcome | [Task routing](docs/api.md#task-routing) |
| Debug a missing tool or empty search | [Troubleshooting](docs/clients.md#troubleshooting) |
| Review changes or contribute | [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) |

Requires Python 3.10+ and SQLite with FTS5 and JSON support. In a dedicated Python environment, `python -m pip install .` also works. Run `agent-mem` directly in that environment.
