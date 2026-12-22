"""兼容旧日志入口，调度与结果共用事务表。"""

import argparse
import json
from collections import Counter
from uuid import uuid4

from agent_mem.store import Scope, Store, iso


def log_dispatch(from_channel, from_agent, to_agent, task, intent, result, duration=0, detail=""):
    store = Store(scope=Scope(from_agent))
    if result not in ("success", "fail"):
        raise ValueError("结果须为 success 或 fail")
    with store.connect(True) as db:
        ts = store.clock()
        db.execute(
            """INSERT INTO jobs(id,owner,agent,task,intent,channel,started,finished,result,duration,detail,quality)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                uuid4().hex,
                from_agent,
                to_agent,
                task,
                intent,
                from_channel,
                ts - duration,
                ts,
                result,
                duration,
                detail,
                float(result == "success"),
            ),
        )
        return db.execute("SELECT count(*) FROM jobs WHERE finished IS NOT NULL").fetchone()[0]


def query_recent(limit=20, agent="", result_filter="", *, store=None):
    # 旧 CLI 是本地管理员视图，服务端始终显式限定 owner。
    sql = "SELECT * FROM jobs WHERE finished IS NOT NULL"
    args = []
    if store:
        sql += " AND owner=?"
        args.append(store.agent)
    if agent:
        sql += " AND agent=?"
        args.append(agent)
    if result_filter:
        sql += " AND result=?"
        args.append(result_filter)
    with (store or Store()).connect() as db:
        return [
            dict(
                r,
                task_id=r["id"],
                to_agent=r["agent"],
                from_agent=r["owner"],
                from_channel=r["channel"],
                timestamp=iso(r["finished"]),
            )
            for r in db.execute(
                sql + " ORDER BY finished DESC,rowid DESC LIMIT ?", [*args, max(0, limit)]
            )
        ]


def get_stats():
    entries = query_recent(2**31)
    return {
        "total": len(entries),
        "agents": Counter(r["agent"] for r in entries),
        "channels": Counter(r["channel"] for r in entries),
        "results": Counter(r["result"] for r in entries),
    }


def sync_to_engine():
    # 日志已在同一 SQLite 库中，无需再次同步。
    return 0


# === CLI ===


def main():
    parser = argparse.ArgumentParser(description="调度链路日志")
    sub = parser.add_subparsers(dest="cmd")

    p_record = sub.add_parser("record")
    p_record.add_argument("--from-channel", default="webchat")
    p_record.add_argument("--from-agent", default="main")
    p_record.add_argument("--to-agent", required=True)
    p_record.add_argument("--task", default="")
    p_record.add_argument("--intent", default="")
    p_record.add_argument("--result", default="success")
    p_record.add_argument("--duration", type=float, default=0)
    p_record.add_argument("--detail", default="")

    p_query = sub.add_parser("query")
    p_query.add_argument("--limit", type=int, default=20)
    p_query.add_argument("--agent", default="")
    p_query.add_argument("--result", default="")

    sub.add_parser("stats")
    sub.add_parser("sync")

    args = parser.parse_args()

    if args.cmd == "record":
        n = log_dispatch(
            args.from_channel,
            args.from_agent,
            args.to_agent,
            args.task,
            args.intent,
            args.result,
            args.duration,
            args.detail,
        )
        print(json.dumps({"ok": True, "entries": n}))

    elif args.cmd == "query":
        result = query_recent(args.limit, args.agent, args.result)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    elif args.cmd == "stats":
        stats = get_stats()
        print(json.dumps(stats, indent=2, ensure_ascii=False))

    elif args.cmd == "sync":
        n = sync_to_engine()
        print(json.dumps({"ok": True, "synced": n}))

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
