"""增量同步 Markdown，显式导入旧 HOT 日志。只读取指定目录，不移动原始文件。"""

import hashlib
import json
import re
from contextlib import nullcontext
from pathlib import Path

from agent_mem.store import Scope, Store, timestamp


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def source_time(path):
    match = re.match(r"^(\d{4}-\d\d-\d\d)(?!\d)", path.name)
    if match:
        try:
            return timestamp(match[1])
        except ValueError:
            pass
    return path.stat().st_mtime


def sync_markdown(store, root=None, *, dry_run=False, connection=None):
    root = Path(root).resolve() if root else store.base
    folder = root / "memory"
    paths = [
        p
        for p in [root / "MEMORY.md", *sorted(folder.glob("*.md"))]
        if p.is_file() and not p.is_symlink() and not p.name.startswith(".")
    ]
    prefix = "md:" + digest(str(root)) + ":"
    stats = {"files": len(paths), "added": 0, "removed": 0, "unchanged": 0, "preserved_edits": 0}
    with nullcontext(connection) if connection is not None else store.connect(True) as db:
        old = {
            (r["source"], r["fingerprint"]): r["memory_id"]
            for r in db.execute(
                "SELECT * FROM imports WHERE owner=? AND source LIKE ?", (store.agent, prefix + "%")
            )
        }
        for path in paths:
            src = path.relative_to(root).as_posix()
            key = prefix + src
            when = source_time(path)
            facts = store.extractor.extract_facts(path.read_text(encoding="utf-8"), path.stem)
            seen = set()
            for fact in facts:
                text = fact["text"]
                fp = digest(text)
                if fp in seen:
                    continue
                seen.add(fp)
                if old.pop((key, fp), None):
                    stats["unchanged"] += 1
                    continue
                stats["added"] += 1
                score = fact["importance"]
                if src == "MEMORY.md":
                    score = max(7, score)
                mid = store.add(
                    text,
                    channel="markdown",
                    source=src,
                    occurred=when,
                    importance=score,
                    category=fact["category"],
                    db=db,
                )
                db.execute("INSERT INTO imports VALUES(?,?,?,?)", (store.agent, key, fp, mid))
        for (key, fp), mid in old.items():
            row = db.execute(
                "SELECT revision FROM memories WHERE id=? AND owner=?", (mid, store.agent)
            ).fetchone()
            # 保留用户手工更正及其来源指纹，原始行恢复时不能复活旧版本。
            if row and row["revision"] > 1:
                stats["preserved_edits"] += 1
                continue
            if row:
                store._purge(db, mid)
                stats["removed"] += 1
            db.execute(
                "DELETE FROM imports WHERE owner=? AND source=? AND fingerprint=?",
                (store.agent, key, fp),
            )
        if dry_run:
            db.rollback()
    return stats


def migrate(root, legacy, *, apply=False):
    legacy = Path(legacy).expanduser().resolve()
    if not (legacy / "memory").is_dir() and not (legacy / "MEMORY.md").is_file():
        raise ValueError("需要包含 memory/ 或 MEMORY.md 的工作区")
    store = Store(root)
    agents = {
        p: Store(root, Scope(p.stem))
        for p in sorted((legacy / "memory" / "hot_cache").glob("*.json"))
        if not p.is_symlink()
    }
    with store.connect(True) as db:
        stats = sync_markdown(store, legacy, connection=db)
        stats.update(hot=0, skipped_internal=0)
        for path, agent in agents.items():
            if path.is_symlink():
                continue
            for row in json.loads(path.read_text(encoding="utf8")):
                if row["channel"] == "internal":
                    stats["skipped_internal"] += 1
                    continue
                fp = digest(json.dumps(row, sort_keys=True, ensure_ascii=False))
                if db.execute(
                    "SELECT 1 FROM imports WHERE owner=? AND source='hot' AND fingerprint=?",
                    (agent.agent, fp),
                ).fetchone():
                    continue
                stats["hot"] += 1
                mid = agent.add(
                    row["text"],
                    channel=row["channel"],
                    importance=row.get("importance", 5),
                    occurred=row["timestamp"],
                    dispatch_from=row.get("dispatch_from", ""),
                    db=db,
                )
                db.execute("INSERT INTO imports VALUES(?, 'hot', ?, ?)", (agent.agent, fp, mid))
        # 预览和实际导入走同样的校验与去重路径，在提交前撤回预览事务。
        if not apply:
            db.rollback()
    return stats
