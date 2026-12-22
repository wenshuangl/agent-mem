"""SQLite 是唯一事实来源。HOT、归档和共享只改变可见性，不复制正文。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from agent_mem.memory.enhanced_extractor import EnhancedFactExtractor
from agent_mem.memory.multi_agent_share import MultiAgentMemory

DAY = 86400
HOT = 7200
KINDS = ("working", "episodic", "semantic", "procedural", "experience")
PRIVATE = {"person", "personal", "preference"}


def home():
    return Path(os.getenv("AGENT_MEM_HOME") or Path.home() / ".agent-mem").expanduser().resolve()


def now():
    return datetime.now(timezone.utc).timestamp()


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def timestamp(value):
    if isinstance(value, (float, int)):
        return float(value)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp()


def tier(ts, importance, at):
    if importance >= 7:
        return "core"
    age = at - ts
    if age < HOT:
        return "working"
    if age < DAY:
        return "short_term"
    return "long_term" if age < 30 * DAY else "archived"


def tokens(text):
    """中日韩汉字用相邻双字和单字，保留英文及版本号中的数字。"""
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.casefold()):
        if part.isascii():
            yield part
        else:
            yield from part
            yield from (part[i : i + 2] for i in range(len(part) - 1))


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[\w-]{1,80}", value):
        raise ValueError("身份只允许字母、数字、汉字、下划线和短横线")
    return value


@dataclass(frozen=True)
class Scope:
    agent: str = "main"
    user: str = "default"
    project: str = "default"

    def __post_init__(self):
        for value in (self.agent, self.user, self.project):
            identifier(value)


SCHEMA = """
CREATE TABLE IF NOT EXISTS memories(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, channel TEXT NOT NULL, source TEXT NOT NULL,
 category TEXT NOT NULL, kind TEXT NOT NULL, importance INTEGER NOT NULL,
 confidence REAL NOT NULL, occurred REAL NOT NULL, expires REAL,
 revision INTEGER NOT NULL, hidden INTEGER DEFAULT 0, deleted INTEGER DEFAULT 0,
 last_accessed REAL, accesses INTEGER DEFAULT 0, dispatch_from TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS versions(
 memory_id TEXT, revision INTEGER, text TEXT NOT NULL, valid_from REAL, valid_until REAL,
 PRIMARY KEY(memory_id,revision)
);
CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(memory_id UNINDEXED, words);
CREATE TABLE IF NOT EXISTS shares(memory_id TEXT, recipient TEXT, PRIMARY KEY(memory_id,recipient));
CREATE TABLE IF NOT EXISTS imports(owner TEXT, source TEXT, fingerprint TEXT, memory_id TEXT,
 PRIMARY KEY(owner,source,fingerprint));
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, owner TEXT, agent TEXT, task TEXT, intent TEXT, channel TEXT,
 started REAL, finished REAL, result TEXT, duration REAL, detail TEXT, quality REAL, trace TEXT
);
CREATE INDEX IF NOT EXISTS job_owner ON jobs(owner,finished);
CREATE INDEX IF NOT EXISTS by_owner ON memories(owner,occurred);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS links(memory_id TEXT, entity TEXT, PRIMARY KEY(memory_id,entity));
CREATE INDEX IF NOT EXISTS by_entity ON links(entity);
CREATE VIEW IF NOT EXISTS current AS
 SELECT m.rowid AS seq,m.*,v.text,v.valid_from FROM memories m JOIN versions v
 ON m.id=v.memory_id AND m.revision=v.revision WHERE m.deleted=0;
"""


class Store:
    def __init__(self, root=None, scope=None, clock=None):
        self.root = Path(root).expanduser().resolve() if root else home()
        self.scope = scope or Scope()
        self.clock = clock or now
        self.agent = self.scope.agent
        self.base = self.root
        if (self.scope.user, self.scope.project) != ("default", "default"):
            key = hashlib.sha256(
                json.dumps([self.scope.user, self.scope.project]).encode()
            ).hexdigest()
            self.base = self.root / "spaces" / key
        self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.directory = self.base / "memory"
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.base / "agent-mem.sqlite3"
        if not self.path.exists():
            self.path.touch(mode=0o600, exist_ok=True)
        self.extractor = EnhancedFactExtractor()
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def _index(self, db, mid, text):
        db.execute("DELETE FROM terms WHERE memory_id=?", (mid,))
        db.execute("DELETE FROM links WHERE memory_id=?", (mid,))
        if text:
            db.execute("INSERT INTO terms VALUES(?,?)", (mid, " ".join(tokens(text))))
            entities = self.extractor.extract_entities_from_line(text)
            entities.extend(re.findall(r"#[\w-]+|[a-zA-Z][a-zA-Z0-9_-]{2,}", text))
            db.executemany(
                "INSERT OR IGNORE INTO links VALUES(?,?)", [(mid, e.casefold()) for e in entities]
            )

    def add(
        self,
        text,
        *,
        channel="local",
        source="",
        importance=5,
        category=None,
        kind=None,
        occurred=None,
        ttl_days=None,
        confidence=1.0,
        dispatch_from="",
        db=None,
    ):
        if db is None:
            with self.connect(True) as conn:
                return self.add(
                    text,
                    channel=channel,
                    source=source,
                    importance=importance,
                    category=category,
                    kind=kind,
                    occurred=occurred,
                    ttl_days=ttl_days,
                    confidence=confidence,
                    dispatch_from=dispatch_from,
                    db=conn,
                )
        text = self.validate_text(text)
        if not 1 <= importance <= 10 or not 0 <= confidence <= 1:
            raise ValueError("重要度为 1–10，可信度为 0–1")
        category = category or self.extractor.classify_fact(text)
        kind = kind or ("semantic" if importance >= 7 else "episodic")
        if kind not in KINDS:
            raise ValueError("未知记忆类型")
        ts = self.clock() if occurred is None else timestamp(occurred)
        if ttl_days is None and importance < 7:
            ttl_days = 90
        if ttl_days is not None and not 0 < ttl_days <= 36500:
            raise ValueError("保留天数须为正数且不超过 36500")
        expiry = ts + ttl_days * DAY if ttl_days else None
        mid = uuid4().hex
        db.execute(
            """INSERT INTO memories(id,owner,channel,source,category,kind,importance,confidence,
                    occurred,expires,revision,dispatch_from) VALUES(?,?,?,?,?,?,?,?,?,?,1,?)""",
            (
                mid,
                self.agent,
                channel,
                source or channel,
                category,
                kind,
                importance,
                confidence,
                ts,
                expiry,
                dispatch_from,
            ),
        )
        db.execute("INSERT INTO versions VALUES(?,1,?,?,NULL)", (mid, text, ts))
        self._index(db, mid, text)
        return mid

    @staticmethod
    def validate_text(text):
        if not isinstance(text, str) or not 0 < len(text.strip()) <= 10000:
            raise ValueError("记忆正文须为 1–10000 个字符")
        return text.strip()

    def _owned(self, db, mid):
        row = db.execute(
            "SELECT * FROM current WHERE owner=? AND id=?", (self.agent, mid)
        ).fetchone()
        if not row or (row["expires"] is not None and row["expires"] <= self.clock()):
            raise KeyError("记录不存在或不可操作")
        return row

    def correct(self, mid, text, revision=None, *, db=None):
        if db is None:
            with self.connect(True) as conn:
                return self.correct(mid, text, revision, db=conn)
        row = self._owned(db, mid)
        text = self.validate_text(text)
        if revision is not None and row["revision"] != revision:
            raise ValueError("记录已更新，请刷新后重试")
        if row["text"] == text:
            return row["revision"]
        ts = self.clock()
        new = row["revision"] + 1
        db.execute(
            "UPDATE versions SET valid_until=? WHERE memory_id=? AND valid_until IS NULL", (ts, mid)
        )
        db.execute("INSERT INTO versions VALUES(?,?,?,?,NULL)", (mid, new, text, ts))
        category = self.extractor.classify_fact(text)
        if category == "general" or row["category"] in PRIVATE:
            category = row["category"]
        db.execute("UPDATE memories SET revision=?,category=? WHERE id=?", (new, category, mid))
        # 共享授权只对确认过的那一版有效。
        db.execute("DELETE FROM shares WHERE memory_id=?", (mid,))
        self._index(db, mid, text)
        return new

    def history(self, mid):
        with self.connect() as db:
            self._owned(db, mid)
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM versions WHERE memory_id=? ORDER BY revision", (mid,)
                )
            ]

    def share(self, mid, recipient, enabled=True):
        identifier(recipient)
        with self.connect(True) as db:
            row = self._owned(db, mid)
            if enabled:
                if recipient == self.agent or not self._allowed(
                    row, recipient, MultiAgentMemory(self.directory)
                ):
                    raise ValueError("此类别或接收方不允许共享")
                db.execute("INSERT OR IGNORE INTO shares VALUES(?,?)", (mid, recipient))
            else:
                db.execute("DELETE FROM shares WHERE memory_id=? AND recipient=?", (mid, recipient))

    def _allowed(self, row, agent, rules):
        return (
            row["category"] not in PRIVATE
            and self.extractor.classify_fact(row["text"]) not in PRIVATE
            and rules.can_share(row["category"], agent)
        )

    def rows(self, *, hot=False, archive=False, owned=False, db=None, match=None, ids=None):
        if db is None:
            with self.connect() as conn:
                return self.rows(
                    hot=hot, archive=archive, owned=owned, db=conn, match=match, ids=ids
                )
        ts = self.clock()
        sql = """SELECT * FROM current WHERE (expires IS NULL OR expires>?) AND occurred<=?
                 AND (owner=? OR id IN (SELECT memory_id FROM shares WHERE recipient=?))"""
        args = [ts, ts, self.agent, self.agent]
        if match:
            sql += " AND id IN (SELECT memory_id FROM terms WHERE terms MATCH ?)"
            args.append(match)
        if ids is not None:
            sql += " AND id IN (SELECT value FROM json_each(?))"
            args.append(json.dumps(list(ids)))
        if hot:
            sql += " AND occurred>? AND hidden=0"
            args.append(ts - HOT)
        elif not archive:
            sql += " AND (importance>=7 OR occurred>?)"
            args.append(ts - 30 * DAY)
        rules = MultiAgentMemory(self.directory)
        result = []
        for row in db.execute(sql + " ORDER BY occurred DESC,seq DESC", args):
            if row["owner"] != self.agent and (owned or not self._allowed(row, self.agent, rules)):
                continue
            item = dict(row)
            item["tier"] = tier(item["occurred"], item["importance"], ts)
            item["timestamp"] = iso(item["occurred"])
            item["date"] = item["timestamp"][:10]
            item["memory_id"] = item["id"]
            result.append(item)
        return result

    def _purge(self, db, mid):
        db.execute("DELETE FROM versions WHERE memory_id=?", (mid,))
        db.execute("DELETE FROM shares WHERE memory_id=?", (mid,))
        self._index(db, mid, None)
        db.execute("DELETE FROM memories WHERE id=?", (mid,))
        # 保留来源指纹，防止原文未变的 Markdown 使已删除记录复活。

    def delete(self, mid, revision=None):
        with self.connect(True) as db:
            row = self._owned(db, mid)
            if revision is not None and row["revision"] != revision:
                raise ValueError("记录已更新，请刷新后重试")
            self._purge(db, mid)

    def cleanup(self):
        with self.connect(True) as db:
            ids = db.execute(
                "SELECT id FROM memories WHERE owner=? AND expires<=?", (self.agent, self.clock())
            ).fetchall()
            for row in ids:
                self._purge(db, row[0])
            return len(ids)
