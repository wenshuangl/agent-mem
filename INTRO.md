# AgentMem 1.0

[Quick start](README.md) · [中文快速开始](README.zh.md) · [Client configuration](docs/clients.md) · [Storage and API](docs/reference.md)

AgentMem keeps project facts, decisions and task outcomes in a local SQLite database. An MCP client can launch it over stdio. Python applications can call the library, and other applications can use an authenticated loopback HTTP service. The same service includes a browser console for inspecting and editing memories.

Working memory is a view over durable records. Corrections create a new revision and invalidate existing shares. A user and project identify a database, and an agent identifies an owner within that database. Clients configured with the same identity share the same records.

The default installation uses local keyword retrieval. Optional vector search adds Chroma and downloads an embedding model on first use. The project uses the MIT license.
