"""兼容 v0.2 HOT API。清空 HOT 不会删除长期记忆。"""

import argparse
import json

from agent_mem.store import HOT, Scope, Store

MAX_PER_AGENT = 20
HOT_TTL_HOURS = 2


def write_conversation(agent_id, channel, text, importance=5, dispatch_from=""):
    store = Store(scope=Scope(agent_id))
    store.add(text, channel=channel, importance=importance, dispatch_from=dispatch_from)
    return min(len(store.rows(hot=True)), MAX_PER_AGENT)


def query_recent(agent_id, channel="", limit=5):
    rows = Store(scope=Scope(agent_id)).rows(hot=True)[:MAX_PER_AGENT]
    return [r for r in rows if not channel or r["channel"] == channel][: max(limit, 0)]


def get_status():
    store = Store()
    with store.connect() as db:
        agents = {
            r[0]: min(r[1], MAX_PER_AGENT)
            for r in db.execute(
                "SELECT owner,count(*) FROM current WHERE hidden=0 AND occurred>? AND occurred<=? AND (expires IS NULL OR expires>?) GROUP BY owner",
                (store.clock() - HOT, store.clock(), store.clock()),
            )
        }
    return {"agents": len(agents), "total_entries": sum(agents.values()), "per_agent": agents}


status = get_status


def clear_agent(agent_id):
    store = Store(scope=Scope(agent_id))
    with store.connect(True) as db:
        return bool(
            db.execute(
                "UPDATE memories SET hidden=1 WHERE owner=? AND hidden=0", (agent_id,)
            ).rowcount
        )


def cleanup_expired():
    store = Store()
    with store.connect(True) as db:
        return db.execute(
            "UPDATE memories SET hidden=1 WHERE hidden=0 AND occurred<=?", (store.clock() - HOT,)
        ).rowcount


def main():
    parser = argparse.ArgumentParser(description="HOT层：实时会话缓存")
    sub = parser.add_subparsers(dest="cmd")

    p_write = sub.add_parser("write")
    p_write.add_argument("--agent", required=True)
    p_write.add_argument("--channel", required=True)
    p_write.add_argument("--text", required=True)
    p_write.add_argument("--importance", type=int, default=5)
    p_write.add_argument("--dispatch-from", default="")

    p_query = sub.add_parser("query")
    p_query.add_argument("--agent", required=True)
    p_query.add_argument("--channel", default="")
    p_query.add_argument("--limit", type=int, default=5)

    p_clear = sub.add_parser("clear")
    p_clear.add_argument("--agent", required=True)

    sub.add_parser("cleanup")
    sub.add_parser("status")

    args = parser.parse_args()

    if args.cmd == "write":
        n = write_conversation(
            args.agent, args.channel, args.text, args.importance, args.dispatch_from
        )
        print(json.dumps({"ok": True, "entries": n}))

    elif args.cmd == "query":
        result = query_recent(args.agent, args.channel, args.limit)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    elif args.cmd == "clear":
        ok = clear_agent(args.agent)
        print(json.dumps({"ok": ok}))

    elif args.cmd == "cleanup":
        n = cleanup_expired()
        print(json.dumps({"ok": True, "cleaned": n}))

    elif args.cmd == "status":
        print(json.dumps(get_status(), indent=2, ensure_ascii=False))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
