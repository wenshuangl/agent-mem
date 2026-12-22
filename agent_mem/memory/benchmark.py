"""固定离线评测，走与服务相同的检索入口，不读取真实记忆。"""

import json
import tempfile

from agent_mem.memory.memory_recall import MemoryRecall
from agent_mem.store import DAY, Scope, Store


def run():
    corpus = [
        "广告素材复盘采用千川投放转化率和 ROI",
        "下周产品评审会改到星期四",
        "订单报表每天九点发送",
        "发布服务前执行数据库备份",
        "Python API 使用 pytest 回归测试",
        "偏好中文，先说结论",
        "Team planning is on Monday",
        "Cache eviction uses a 2 hour TTL",
        "Postgres database migration rollback",
        "Service deployment rollback checklist",
        "API error budgets and availability",
        "订单服务每晚备份",
    ]
    cases = [
        ("千川 ROI", 0),
        ("产品评审", 1),
        ("订单报表", 2),
        ("数据库备份", 3),
        ("pytest API", 4),
        ("先说结论", 5),
        ("planning Monday", 6),
        ("cache ttl", 7),
        ("database rollback", 8),
        ("deployment checklist", 9),
        ("error budgets", 10),
        ("订单服务", 11),
    ]
    with tempfile.TemporaryDirectory() as root:
        store = Store(root)
        ids = [store.add(text) for text in corpus]
        Store(root, Scope("other")).add("隔离样本")
        expired = store.add("过期样本", occurred=store.clock() - DAY * 2, ttl_days=1)
        old = store.add("旧版本样本")
        store.correct(old, "修订后事实")
        recall = MemoryRecall(store)
        ranks = []
        for query, index in cases:
            results = [row["id"] for row in recall.search(query, 3, track=False)]
            ranks.append(results.index(ids[index]) + 1 if ids[index] in results else None)
        return {
            "queries": len(cases),
            "top1": ranks.count(1) / len(cases),
            "recall_at_3": sum(bool(x) for x in ranks) / len(cases),
            "mrr_at_3": sum(1 / x for x in ranks if x) / len(cases),
            "cross_agent_hits": len(recall.search("隔离")),
            "expired_hits": sum(r["id"] == expired for r in recall.search("过期")),
            "stale_hits": len(recall.search("旧版本")),
        }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
