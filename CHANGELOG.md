# Changelog

## 1.0.0 · main

[Compare with the v0.2 snapshot](https://github.com/wenshuangl/agent-mem/compare/66376dc...main) · [Migration guide](docs/migration.md)

### For users

- Run a local MCP server with seven tools, or restrict a client to search and context. Generate a client configuration with fixed scope and data directory.
- Inspect, search, correct and delete records in the browser console. Use the same store from HTTP and Python.
- Keep project decisions in SQLite. Corrections retain owner-visible history and revoke previous shares. New searches use the current revision.
- Track task outcomes by ID and use past quality within each intent. Applications decide whether to run the recommended worker.

### Upgrade notes

- The HOT interface now reads a two-hour window of durable records. Clearing that window does not delete the stored facts.
- The default data root is `~/.agent-mem`. Import old files explicitly. Previously generated indexes and dispatch statistics are not imported.
- The default install uses local keyword search. Chroma is optional and requires the vector extra.
- Python packaging uses pyproject.toml. Scripts that directly invoked setup.py should switch to `python -m pip install .` or uv.

### Reliability

- Imported notes retain manual revisions when a source line disappears. Preview runs the same validation and duplicate detection as apply.
- Invalid sharing rules deny access. Blank task IDs cannot complete another pending task. MCP launch settings preserve a custom data directory.

## 0.2.0 · 2026-05-19

[Historical source](https://github.com/wenshuangl/agent-mem/tree/66376dc68c81833f0fb380026e7d457098f4e148) with JSON caches, Markdown utilities and task routing.
