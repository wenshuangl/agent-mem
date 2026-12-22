"""AgentMem 命令行，显式选择调用身份。"""

import argparse
import json
import os
from pathlib import Path

from agent_mem.core.engine_v2 import MemoryEngine
from agent_mem.ingest import migrate
from agent_mem.memory.memory_recall import MemoryRecall
from agent_mem.store import Scope, Store, home


def scope_args(parser):
    parser.add_argument("--agent", default=os.getenv("AGENT_MEM_AGENT", "main"))
    parser.add_argument("--user", default=os.getenv("AGENT_MEM_USER", "default"))
    parser.add_argument("--project", default=os.getenv("AGENT_MEM_PROJECT", "default"))


def scoped(args):
    return Store(root=getattr(args, "home", None), scope=Scope(args.agent, args.user, args.project))


def main():
    from agent_mem import __version__

    parser = argparse.ArgumentParser(prog="agent-mem")
    parser.add_argument("--version", action="version", version=__version__)
    scope_args(parser)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    from agent_mem.clients import CLIENTS

    for op, choices in (("config", CLIENTS), ("connect", ("codex", "claude"))):
        cfg = sub.add_parser(op)
        cfg.add_argument("client", choices=choices)
        cfg.add_argument("--read-only", action="store_true")
    mcp = sub.add_parser("mcp")
    mcp.add_argument("--read-only", action="store_true")
    for c in ["daily", "status", "graph", "vector-sync"]:
        sub.add_parser(c)
    write = sub.add_parser("write")
    write.add_argument("text")
    write.add_argument("--importance", type=int, default=5)
    write.add_argument("--channel", default="local")
    write.add_argument("--kind")
    write.add_argument("--ttl-days", type=float)
    export = sub.add_parser("export")
    export.add_argument("path", type=Path)
    search = sub.add_parser("search")
    search.add_argument("query")
    search.add_argument("--archive", action="store_true")
    search.add_argument("--limit", type=int, default=10)
    for c in ["correct", "delete", "history", "share"]:
        item = sub.add_parser(c)
        item.add_argument("id")
        if c == "correct":
            item.add_argument("text")
        if c in ("correct", "delete"):
            item.add_argument("--revision", type=int, required=True)
        if c == "share":
            item.add_argument("recipient")
            item.add_argument("--revoke", action="store_true")
    legacy = sub.add_parser("migrate")
    legacy.add_argument("workspace", type=Path)
    legacy.add_argument("--apply", action="store_true")
    server = sub.add_parser("serve")
    server.add_argument("--port", type=int, default=8765)
    server.add_argument("--open", action="store_true")
    args = parser.parse_args()
    if args.cmd == "doctor":
        import asyncio

        from agent_mem.doctor import check

        print(json.dumps(asyncio.run(check()), indent=2))
        return
    if args.cmd in ("config", "connect"):
        from agent_mem.clients import config, connect

        scope = Scope(args.agent, args.user, args.project)
        if args.cmd == "config":
            print(config(args.client, scope, args.read_only))
        else:
            connect(args.client, scope, args.read_only)
        return
    s = scoped(args)
    cmd = args.cmd
    if cmd == "serve":
        from agent_mem.server import serve

        serve(s, args.port, args.open)
        return
    if cmd == "mcp":
        from agent_mem.mcp_server import build

        build(s, args.read_only).run()
        return
    if cmd == "migrate":
        if s.scope != Scope():
            parser.error("迁移按原有 Agent 身份导入到默认空间，不能指定其他身份")
        out = migrate(home(), args.workspace, apply=args.apply)
    elif cmd == "write":
        out = {
            "id": s.add(
                args.text,
                importance=args.importance,
                channel=args.channel,
                kind=args.kind,
                ttl_days=args.ttl_days,
            )
        }
    elif cmd == "export":
        path = args.path.expanduser().resolve()
        if (
            path.suffix.lower() != ".md"
            or path == s.base / "MEMORY.md"
            or path.parent == s.directory
        ):
            parser.error("请在同步目录外指定新的 .md 文件")
        rows = s.rows(owned=True, archive=True)
        try:
            with os.fdopen(
                os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w", encoding="utf8"
            ) as file:
                for row in rows:
                    file.write(
                        f"## {row['date']} · {row['kind']} · v{row['revision']}\n\n{row['text']}\n\n"
                    )
        except FileExistsError:
            parser.error("文件已存在，未覆盖")
        out = {"exported": len(rows), "path": str(path)}
    elif cmd == "search":
        out = MemoryRecall(s).search(args.query, args.limit, archive=args.archive)
    elif cmd == "correct":
        out = {"revision": s.correct(args.id, args.text, args.revision)}
    elif cmd == "delete":
        s.delete(args.id, args.revision)
        out = {"deleted": True}
    elif cmd == "share":
        s.share(args.id, args.recipient, not args.revoke)
        out = {"shared": not args.revoke}
    elif cmd == "history":
        out = s.history(args.id)
    else:
        engine = MemoryEngine(s)
        out = {
            "daily": engine.process_daily,
            "status": engine.get_status,
            "graph": engine.graph,
            "vector-sync": engine.vector_sync,
        }[cmd]()
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
