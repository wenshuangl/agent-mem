"""统一召回。FTS5 缩小候选集，按可见事实融合排序，返回版本和出处。"""

from __future__ import annotations

import math
import os
from collections import Counter

from agent_mem.ingest import sync_markdown
from agent_mem.store import DAY, Store, now, tokens


class BM25:
    def __init__(self, corpus):
        self.docs = [Counter(tokens(d)) for d in corpus]
        self.avg = sum(sum(d.values()) for d in self.docs) / max(1, len(self.docs)) or 1
        freq = Counter(word for doc in self.docs for word in doc)
        self.idf = {
            w: math.log(1 + (len(self.docs) - n + 0.5) / (n + 0.5)) for w, n in freq.items()
        }

    def score(self, query):
        terms = set(tokens(query))
        return [
            sum(
                self.idf[w]
                * doc[w]
                * 2.5
                / (doc[w] + 1.5 * (0.25 + 0.75 * sum(doc.values()) / self.avg))
                for w in terms.intersection(doc)
            )
            for doc in self.docs
        ]


class MultiSignalFusion:
    @staticmethod
    def fuse(vector_results, bm25_results, time_bias=0.12, *, at=None, limit=10):
        items = {}
        for row in [*bm25_results, *vector_results]:
            key = row.get("id") or row["text"]
            items.setdefault(key, {}).update(row)
        highest = max((r.get("score", 0) for r in bm25_results), default=0) or 1
        at = now() if at is None else at
        for r in items.values():
            r["vector"] = max(0, 1 - r.get("distance", 1))
            r["bm25"] = r.get("score", 0) / highest
            r["time_score"] = math.exp(-max(0, at - r.get("occurred", at)) / (14 * DAY))
            r["fusion_score"] = (
                0.42 * r["bm25"]
                + 0.32 * r["vector"]
                + time_bias * r["time_score"]
                + 0.07 * r.get("importance", 5) / 10
                + 0.05 * r.get("graph", 0)
                + 0.1 * r.get("exact", 0)
                + 0.02 * min(1, r.get("accesses", 0) / 10)
            ) * (0.7 + 0.3 * r.get("confidence", 1))
        return sorted(items.values(), key=lambda r: r["fusion_score"], reverse=True)[:limit]


class MemoryRecall:
    def __init__(self, store=None, index=None):
        self.store = store or Store()
        self.index = index
        if store is None:
            sync_markdown(self.store)
        if index is None and os.getenv("AGENT_MEM_VECTOR") == "1":
            from agent_mem.memory.index import VectorIndex

            self.index = VectorIndex(self.store)

    def search(self, query, limit=10, *, archive=False, track=True):
        query = query.strip()
        if not query or limit <= 0:
            return []
        if len(query) > 512:
            raise ValueError("查询最多 512 个字符")
        words = list(dict.fromkeys(tokens(query)))
        with self.store.connect() as db:
            db.execute("BEGIN")
            match = " OR ".join('"' + w + '"' for w in words[:128])
            # 允许单个英文前缀（如 Postgres → PostgreSQL），不把短缩写扩展成整篇匹配。
            prefix = len(words) == 1 and words[0].isascii() and len(words[0]) >= 3
            rows = self.store.rows(archive=archive, db=db, match=match + "*" if prefix else match)
            exact = {r["id"] for r in rows if query.casefold() in r["text"].casefold()}
            related = set()
            for mid in sorted(exact)[:10]:
                related.update(
                    r[0]
                    for r in db.execute(
                        """SELECT b.memory_id FROM links a
                    JOIN links b ON a.entity=b.entity WHERE a.memory_id=? AND a.memory_id!=b.memory_id""",
                        (mid,),
                    )
                )
            docs = list(rows) if words else [r for r in rows if r["id"] in exact]
            if related:
                extra = related.difference(r["id"] for r in rows)
                if extra:
                    docs.extend(self.store.rows(archive=archive, db=db, ids=extra))
            if self.index is not None:
                rows = self.store.rows(archive=archive, db=db)
        scores = BM25([r["text"] for r in docs]).score(query)
        lexical = []
        for row, score in zip(docs, scores):
            mid = row["id"]
            if (
                mid not in exact | related
                and len(words) > 1
                and not any(len(w) > 1 and w in row["text"].casefold() for w in words)
            ):
                continue
            lexical.append(
                {**row, "score": score, "exact": int(mid in exact), "graph": int(mid in related)}
            )
        vectors = []
        if self.index is not None:
            visible = {r["id"]: r for r in rows}
            for result in self.index.search(query, max(limit * 2, 10), rows=rows):
                row = visible.get(result["id"])
                if row and row["revision"] == result["revision"]:
                    vectors.append({**row, "distance": result["distance"]})
        ranked = MultiSignalFusion.fuse(
            vectors, lexical, at=self.store.clock(), limit=len(vectors) + len(lexical)
        )
        if self.index is not None:
            # 模型推理可能较慢，返回前再次检查撤权、过期和版本变化。
            current = {
                r["id"]: r["revision"]
                for r in self.store.rows(archive=archive, ids=[r["id"] for r in ranked])
            }
            ranked = [r for r in ranked if current.get(r["id"]) == r["revision"]]
        seen = set()
        result = []
        for row in ranked:
            if row["text"] in seen:
                continue
            seen.add(row["text"])
            result.append(row)
            if len(result) >= limit:
                break
        if track and result:
            with self.store.connect(True) as db:
                db.executemany(
                    "UPDATE memories SET accesses=accesses+1,last_accessed=? WHERE id=? AND revision=? AND owner=?",
                    [
                        (self.store.clock(), r["id"], r["revision"], self.store.agent)
                        for r in result
                    ],
                )
        return result

    def recall(self, query, limit=10):
        rows = self.search(query, limit)
        if not rows:
            return f"ℹ️ 未找到与「{query}」相关的记忆"
        return "\n".join(f"[{r['source']} · v{r['revision']}] {r['text']}" for r in rows)

    def get_recent_memories(self, days=7):
        return "\n".join(
            r["text"] for r in self.store.rows() if r["occurred"] >= self.store.clock() - days * DAY
        )

    def get_context_for_topic(self, topic, budget=1500):
        """按字符计算硬预算，不截断单条事实，保留可追溯来源。"""
        if budget < 1:
            return ""
        lines = []
        for row in self.search(topic, 30, track=False):
            line = f"[{row['source']} v{row['revision']}] {row['text']}"
            cost = len(line) + bool(lines)
            if cost <= budget:
                lines.append(line)
                budget -= cost
        return "\n".join(lines)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--recent", type=int)
    args = parser.parse_args()
    recall = MemoryRecall()
    print(recall.get_recent_memories(args.recent) if args.recent else recall.recall(args.query))
