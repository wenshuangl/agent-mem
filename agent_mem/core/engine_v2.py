"""兼容旧 daily/status 入口。记忆写入时已持久化，无需后台搬运。"""

import argparse
import json
import re
from collections import Counter

from agent_mem import __version__
from agent_mem.ingest import sync_markdown
from agent_mem.memory.knowledge_graph import CAUSAL_PATTERNS
from agent_mem.store import Store, now, tier, timestamp


def get_tier(date_str, importance=5):
    return tier(timestamp(date_str), importance, now())


class MemoryEngine:
    def __init__(self, store=None):
        self.store = store or Store()
        self.memory_dir = self.store.directory
        self.extractor = self.store.extractor
        self.state = self.get_status()

    def process_daily(self):
        stats = {}
        if self.store.agent == "main":
            stats = sync_markdown(self.store)
        stats["expired"] = self.store.cleanup()
        with self.store.connect(True) as db:
            db.execute(
                "INSERT OR REPLACE INTO meta VALUES(?,?)",
                ("daily:" + self.store.agent, self.store.clock()),
            )
        self.state = self.get_status()
        return {**self.state, "sync": stats}

    def get_status(self):
        rows = self.store.rows(archive=True)
        with self.store.connect() as db:
            last = db.execute(
                "SELECT value FROM meta WHERE key=?", ("daily:" + self.store.agent,)
            ).fetchone()
        tiers = Counter(r["tier"] for r in rows)
        return {
            "version": __version__,
            "last_run": last[0] if last else None,
            "total_facts": len(rows),
            "important_facts": tiers["core"],
            "tiers": {
                key: tiers[key]
                for key in ("working", "short_term", "long_term", "archived", "core")
            },
        }

    def graph(self):
        rows = self.store.rows()
        nodes = {r["id"]: {"text": r["text"], "date": r["date"], "mention_count": 1} for r in rows}
        chains = []
        for mid, node in nodes.items():
            for pattern, kind in CAUSAL_PATTERNS:
                if re.search(pattern, node["text"][:500]):
                    chains.append({"trigger": mid, "type": kind})
                    break
        with self.store.connect() as db:
            links = [dict(r) for r in db.execute("SELECT * FROM links") if r["memory_id"] in nodes]
        return {"nodes": nodes, "chains": chains, "links": links}

    def vector_sync(self):
        from agent_mem.memory.index import VectorIndex

        return VectorIndex(self.store).sync()

    def search_vector(self, query, n=5):
        from agent_mem.memory.index import VectorIndex

        return VectorIndex(self.store).search(query, n)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["once", "daily", "status", "graph"], default="once")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    engine = MemoryEngine()
    method = {"status": engine.get_status, "graph": engine.graph}.get(
        args.mode, engine.process_daily
    )
    print(json.dumps(method(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
