import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from agent_mem.core import hot_cache
from agent_mem.core.engine_v2 import MemoryEngine
from agent_mem.ingest import migrate, sync_markdown
from agent_mem.memory.memory_feedback import MemoryFeedback
from agent_mem.memory.memory_recall import MemoryRecall, MultiSignalFusion
from agent_mem.memory.multi_agent_share import MultiAgentMemory
from agent_mem.store import DAY, HOT, Scope, Store, iso


def test_hot_survives_cleanup(monkeypatch):
    ts = 1700000000
    monkeypatch.setattr("agent_mem.store.now", lambda: ts)
    hot_cache.write_conversation("main", "feishu", "以后请用简体中文先给结论", 9)
    assert hot_cache.query_recent("main")[0]["channel"] == "feishu"
    assert not hot_cache.query_recent("main", "webchat")
    assert MemoryEngine().process_daily()["important_facts"] == 1
    ts += 3 * 3600
    assert not hot_cache.query_recent("main")
    assert hot_cache.cleanup_expired() == 1
    assert hot_cache.cleanup_expired() == 0
    assert "先给结论" in MemoryRecall().recall("简体中文")


def test_boundaries():
    ts = 1700000000
    store = Store(clock=lambda: ts)
    store.add("到期测试", importance=3)
    for elapsed, level in [
        (0, "working"),
        (HOT, "short_term"),
        (DAY, "long_term"),
        (30 * DAY, "archived"),
    ]:
        ts = 1700000000 + elapsed
        assert store.rows(archive=True)[0]["tier"] == level
    assert not store.rows()
    ts = 1700000000 + 90 * DAY
    assert store.rows(archive=True) == []
    assert MemoryEngine(store).process_daily()["sync"]["expired"] == 1
    assert store.cleanup() == 0


def test_explicit_ttl_overrides_importance():
    ts = 1700000000
    store = Store(clock=lambda: ts)
    store.add("临时决策", importance=10, ttl_days=1)
    ts += DAY
    assert not store.rows() and store.cleanup() == 1


def test_import_old_file_and_rerun(store):
    file = store.directory / (iso(store.clock() - 60 * DAY)[:10] + ".md")
    file.write_text("开会安排在周四\n开会安排在周四\n我喜欢简洁回答\n")
    e = MemoryEngine(store)
    first = e.process_daily()
    assert first["tiers"]["archived"] == 1 and first["tiers"]["core"] == 1
    assert not store.rows(hot=True)
    graph = e.graph()
    assert e.process_daily()["sync"]["added"] == 0
    assert graph == e.graph()
    assert len(store.rows(archive=True)) == 2
    assert not Store(scope=Scope("advertising-agent")).rows()
    file.write_text("我喜欢周日游泳\n")
    stats = e.process_daily()["sync"]
    assert stats["removed"] == 2 and stats["added"] == 1
    assert not MemoryRecall(store).search("简洁回答")
    file.unlink()
    assert e.process_daily()["total_facts"] == 0


def test_file_change_atomic_and_deleted_not_reimported(store):
    file = store.directory / "notes.md"
    file.write_text("苹果电脑\n第二条内容")
    sync_markdown(store)
    first = store.rows()[0]
    store.delete(first["id"])
    sync_markdown(store)
    assert len(store.rows()) == 1
    file.write_text("一个新条目\n" + "x" * 10001)
    with pytest.raises(ValueError):
        sync_markdown(store)
    assert store.rows()[0]["text"] == "苹果电脑"


def test_import_preview_and_legacy(tmp_path, store):
    old = tmp_path / "legacy" / "memory" / "hot_cache"
    old.mkdir(parents=True)
    entry = {
        "text": "预算调整",
        "timestamp": iso(store.clock()),
        "channel": "feishu",
        "importance": 9,
    }
    path = old / "agent-admin.json"
    path.write_text(json.dumps([entry, dict(entry, channel="internal")]))
    prev = path.read_bytes()
    assert migrate(store.root, old.parents[1])["hot"] == 1
    assert not hot_cache.query_recent("agent-admin")
    assert migrate(store.root, old.parents[1], apply=True)["skipped_internal"] == 1
    assert migrate(store.root, old.parents[1], apply=True)["hot"] == 0
    assert len(hot_cache.query_recent("agent-admin")) == 1
    assert path.read_bytes() == prev and not store.rows()


@pytest.mark.parametrize(
    "category,text",
    [
        ("preference", "偏好简短"),
        ("personal", "个人安排"),
        ("person", "联系人"),
        ("tech", "我喜欢 Python"),
    ],
)
def test_private_never_shared(store, category, text):
    mid = store.add(text, category=category, importance=8)
    with pytest.raises(ValueError):
        store.share(mid, "tech-expert")
    assert not Store(scope=Scope("tech-expert")).rows()


def test_acl_and_revocation(store):
    mid = store.add("项目 API 升级", category="tech")
    peer = Store(scope=Scope("tech-expert"))
    assert not peer.rows()
    store.share(mid, peer.agent)
    assert peer.rows()[0]["id"] == mid
    for other in (
        Scope("main", "alice"),
        Scope("tech-expert", "default", "other"),
        Scope("finance-assistant"),
    ):
        assert not Store(scope=other).rows()
    for op in [
        lambda: peer.correct(mid, "修改"),
        lambda: peer.history(mid),
        lambda: peer.delete(mid),
    ]:
        with pytest.raises(KeyError):
            op()
    rules = MultiAgentMemory(store.directory)
    rules.set_share_rule("tech", [], False)
    assert not peer.rows()
    rules.set_share_rule("tech", [peer.agent])
    assert peer.rows()
    store.correct(mid, "新的 API 版本", 1)
    assert not peer.rows()
    store.share(mid, peer.agent)
    store.share(mid, peer.agent, False)
    assert not peer.rows()


def test_feedback_corrects_recall_and_resync(store):
    (store.directory / "plan.md").write_text("项目周会时间是每周二，所有协作人员需要按时参加。")
    fb = MemoryFeedback(store.directory)
    fb.add_feedback("项目周会时间是每周二改成每周三")
    assert fb.apply_feedback(0)["status"] == "applied"
    out = MemoryRecall().recall("项目周会时间")
    assert "每周三" in out and "周二" not in out
    assert not MemoryRecall().search("周二")


def test_version_conflict_and_delete(store):
    mid = store.add("旧计划")
    assert store.correct(mid, "全新安排", 1) == 2
    with pytest.raises(ValueError):
        store.correct(mid, "覆盖", 1)
    with pytest.raises(ValueError):
        store.delete(mid, 1)
    hist = store.history(mid)
    assert hist[0]["valid_until"] == hist[1]["valid_from"]
    store.delete(mid, 2)
    with store.connect() as db:
        for name in ("versions", "terms", "memories", "links"):
            assert db.execute("SELECT count(*) FROM " + name).fetchone()[0] == 0


def test_parallel_no_lost_writes(store):
    def save(i):
        return Store().add("并发写入" + str(i))

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(save, range(48)))
    assert len(set(ids)) == len(store.rows()) == 48
    assert len(hot_cache.query_recent("main", limit=100)) == 20


def test_graph_and_budget(store):
    store.add("蓝鸟项目 #alpha 完成了上线")
    store.add("发布清单 #alpha")
    recall = MemoryRecall(store)
    rows = recall.search("蓝鸟")
    assert rows[0]["text"].startswith("蓝鸟") and rows[1]["graph"] == 1
    assert len(recall.get_context_for_topic("蓝鸟", 25)) <= 25
    assert recall.get_context_for_topic("蓝鸟", 1) == ""
    assert MemoryEngine(store).graph()["chains"]


def test_zero_distance():
    row = MultiSignalFusion.fuse([{"text": "精确匹配", "distance": 0}], [])[0]
    assert row["vector"] == 1


def test_vector_index(store):
    pytest.importorskip("chromadb")
    from agent_mem.memory.index import VectorIndex

    def embed(texts):
        return [[1.0, 0.0] if "交通" in t or "汽车" in t else [0.0, 1.0] for t in texts]

    mid = store.add("汽车")
    store.add("水果")
    index = VectorIndex(store, embed)
    recall = MemoryRecall(store, index=index)
    assert recall.search("交通")[0]["id"] == mid
    assert index.sync() == 0
    store.correct(mid, "苹果")
    assert recall.search("交通") == []
    assert index.collection.count() == 2
    store.delete(mid)
    assert index.sync() == 0 and index.collection.count() == 1


def test_stale_vectors_never_override_sqlite(store):
    old = store.add("旧结论")
    store.correct(old, "新结论")

    class Stale:
        def search(self, *args, **kwargs):
            return [{"id": old, "text": "旧结论", "revision": 1, "distance": 0}, {"id": "foreign"}]

    results = MemoryRecall(store, Stale()).search("旧结论")
    assert [r["text"] for r in results] == ["新结论"]
    assert results[0]["vector"] == 0


def test_default_embedding_api():
    pytest.importorskip("chromadb")
    from tokenizers import Tokenizer

    # Chroma 的内置 ONNX 编码器调用这两个方法。CI 无需下载模型。
    assert callable(Tokenizer.enable_truncation)
    assert callable(Tokenizer.enable_padding)


def test_damaged_policy_denies_shared_read(store):
    mid = store.add("API 日志格式", category="tech")
    store.share(mid, "tech-expert")
    (store.directory / ".share-config.json").write_text("{")
    assert Store(scope=Scope("tech-expert")).rows() == []


def test_separate_users_same_project(store):
    a = Store(scope=Scope("helper", "alice", "shared"))
    b = Store(scope=Scope("helper", "bob", "shared"))
    a.add("私人偏好")
    assert not b.rows() and not store.rows()


def test_broken_legacy_file_rolls_back_all(tmp_path, store):
    folder = tmp_path / "old" / "memory" / "hot_cache"
    folder.mkdir(parents=True)
    (folder.parent / "example.md").write_text("旧项目笔记")
    (folder / "helper.json").write_text("[")
    with pytest.raises(ValueError):
        migrate(store.root, folder.parents[1], apply=True)
    assert not store.rows()


def test_revoked_during_slow_vector_search(store):
    mid = store.add("API 服务", category="tech")
    store.share(mid, "tech-expert")

    class Slow:
        def search(self, *args, **kwargs):
            store.share(mid, "tech-expert", False)
            return [{"id": mid, "revision": 1, "distance": 0.0}]

    peer = Store(scope=Scope("tech-expert"))
    assert not MemoryRecall(peer, Slow()).search("API")


def test_punctuation_does_not_return_unrelated_memories(store):
    store.add("部署成功 ✅")
    store.add("无关条目")
    recall = MemoryRecall(store)
    assert [r["text"] for r in recall.search("✅")] == ["部署成功 ✅"]
    assert not recall.search("!!!")


def test_markdown_sync_preserves_manual_revisions(store):
    source = store.directory / "meeting.md"
    source.write_text("会议在周二", encoding="utf8")
    sync_markdown(store)
    mid = store.rows()[0]["id"]
    store.correct(mid, "会议在周三", 1)
    source.unlink()
    stats = sync_markdown(store)
    assert stats["removed"] == 0 and stats["preserved_edits"] == 1
    source.write_text("会议在周二", encoding="utf8")
    assert sync_markdown(store)["added"] == 0
    assert [r["text"] for r in store.rows()] == ["会议在周三"]
    assert len(store.history(mid)) == 2


def test_migration_preview_validates_and_deduplicates(tmp_path, store):
    old = tmp_path / "old" / "memory" / "hot_cache"
    old.mkdir(parents=True)
    path = old / "main.json"
    row = {"channel": "cli", "timestamp": iso(store.clock()), "text": "测试"}
    path.write_text(json.dumps([row, row]))
    preview = migrate(store.root, old.parents[1])
    assert preview["hot"] == 1 and not store.rows()
    assert preview == migrate(store.root, old.parents[1], apply=True)
    path.write_text(json.dumps([dict(row, timestamp="invalid")]))
    with pytest.raises(ValueError):
        migrate(store.root, old.parents[1])


@pytest.mark.parametrize(
    "invalid",
    [
        {},
        None,
        {
            "isolation": [],
            "default_rules": {},
            "share_rules": {"tech": {"enabled": "false", "agents": "tech-expert"}},
        },
    ],
)
def test_invalid_rule_shape_denies_access(store, invalid):
    mid = store.add("API 部署", category="tech")
    store.share(mid, "tech-expert")
    (store.directory / ".share-config.json").write_text(json.dumps(invalid))
    assert not Store(scope=Scope("tech-expert")).rows()


def test_english_word_prefix(store):
    store.add("PostgreSQL deployment")
    store.add("postcard")
    assert [r["text"] for r in MemoryRecall(store).search("Postgres")] == ["PostgreSQL deployment"]
