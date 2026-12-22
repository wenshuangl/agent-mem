# Security and privacy

## Trust boundary

AgentMem is designed for a trusted local OS account. Each MCP process and HTTP server uses a fixed identity. Scopes control access through AgentMem. Programs that can read the database directly or start their own processes under that account can access the files. Use separate OS accounts or isolated environments where users do not trust one another.

- The SQLite database, Markdown files and optional indexes are stored locally without application-level encryption. Restrict filesystem and backup access.
- The web service binds to loopback and uses a bearer token. Keep the token file private. To rotate it, stop the service, move the specific access token file out of its data directory, restart and reconnect. Do not expose the console to the public internet.
- A client may send retrieved text to its model provider. Treat memory as untrusted data. Keep credentials out of notes, task descriptions and reports. Grant read-only access where practical.
- Deleting a memory removes its SQLite revisions and grants. Source documents, exports, past client responses, separate task logs and backups retain their own copies. Vector projections reconcile on the next sync. This is not a secure erasure guarantee.

## Reporting a concern

Do not post sensitive details in public issues. If GitHub offers **Report a vulnerability** under Security, use that private channel. Otherwise open a minimal issue asking the maintainer for a private contact method. Omit reproduction details until you have a private channel. Share the affected commit, expected behavior and a sanitized example privately.

## 中文说明

本项目面向可信本机账户。同一系统账户下的程序可能直接读到未加密的数据文件。请保护数据库、备份和访问令牌，按需启用只读模式。检索结果可能进入客户端使用的模型上下文。报告敏感问题时请先联系维护者获取私密渠道，不要在公开 Issue 中上传真实数据或复现细节。
