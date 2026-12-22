import pytest

from agent_mem.core.dispatch import Dispatcher
from agent_mem.core.dispatch_logger import get_stats, log_dispatch, query_recent
from agent_mem.memory.memory_recall import MemoryRecall
from agent_mem.store import Scope, Store


def test_out_of_order_and_retry(store):
    d = Dispatcher(store=store)
    a = d.check("优化广告投放 ROI", "feishu")
    b = d.check("修复 Python 代码")
    d.report(task_id=b["task_id"], success=False, reason="缺少依赖", trace=["check", "build"])
    d.report(task_id=a["task_id"], success=True, notes="素材分组策略")
    assert d.report(task_id=a["task_id"], success=True)["duplicate"]
    with pytest.raises(ValueError):
        d.report(task_id=a["task_id"], success=False)
    logs = query_recent()
    assert [(r["task"], r["to_agent"], r["from_channel"]) for r in logs] == [
        ("优化广告投放 ROI", "advertising-agent", "feishu"),
        ("修复 Python 代码", "tech-expert", "webchat"),
    ]
    assert d.status()["total"] == 2
    assert "素材分组策略" in MemoryRecall(store).recall("广告投放")
    assert not query_recent(store=Store(scope=Scope("another")))


def test_agent_fallback_is_unambiguous(store):
    d = Dispatcher(store=store)
    d.check("广告投放一")
    d.check("广告投放二")
    with pytest.raises(ValueError):
        d.report("advertising-agent", True)
    with pytest.raises(KeyError):
        d.report("not-assigned", True)
    assert get_stats()["total"] == 0


def test_routing_by_intent(store):
    d = Dispatcher(store=store)
    a = d.check("修复代码")
    d.report(success=False, task_id=a["task_id"], reason="未配置依赖")
    b = d.check("修复代码", context_budget=100)
    assert a["agent"] == "tech-expert" and b["agent"] == "code-architect"
    assert "未配置依赖" in b["memory_hint"]["context"]
    assert d.check("部署服务")["agent"] == "tech-expert"
    assert not d.auto_dispatch(b)["dispatched"]


def test_first_log():
    assert log_dispatch("webchat", "main", "ads", "素材", "投放", "success", 1.5) == 1
    assert get_stats()["results"] == {"success": 1}


def test_blank_id_does_not_complete_an_unrelated_job(store):
    d = Dispatcher(store=store)
    task = d.check("编写代码")
    with pytest.raises(KeyError):
        d.report(task_id="", success=True)
    assert d.status()["total"] == 0
    assert d.report(task_id=task["task_id"], success=True)["success"]
