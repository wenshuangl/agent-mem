"""按意图和过往执行质量选择 Agent，独立任务 ID 关联结果。"""

import json
from uuid import uuid4

from agent_mem.memory.memory_recall import MemoryRecall
from agent_mem.store import Store, identifier, iso

INTENTS = {
    "技术开发": {
        "kw": ["修复", "代码", "开发", "编程", "bug", "python", "code", "debug", "refactor"],
        "agents": ["tech-expert", "code-architect"],
    },
    "系统维护": {
        "kw": ["部署", "服务", "备份", "deploy", "backup", "ops"],
        "agents": ["tech-expert", "tools-manager"],
    },
    "数据分析": {
        "kw": ["数据", "分析", "报表", "analytics", "data", "report"],
        "agents": ["data-assistant"],
    },
    "内容创作": {"kw": ["写作", "文案", "撰写", "write", "draft"], "agents": ["writer"]},
    "广告投放": {
        "kw": ["广告", "投放", "素材", "ROI", "campaign", "ads"],
        "agents": ["advertising-agent", "media-buyer"],
    },
    "调研": {"kw": ["研究", "调研", "research", "survey"], "agents": ["researcher"]},
}


def load_routes(store):
    path = store.base / "routes.json"
    if not path.is_file():
        return INTENTS
    routes = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(routes, dict) or not routes:
        raise ValueError("routes.json 需要非空意图映射")
    for name, rule in routes.items():
        if not isinstance(rule, dict) or not all(
            isinstance(rule.get(k), list)
            and rule[k]
            and all(isinstance(w, str) and w.strip() for w in rule[k])
            for k in ("kw", "agents")
        ):
            raise ValueError(f"无效路由配置 {name}")
        for agent in rule["agents"]:
            identifier(agent)
    return routes


class Dispatcher:
    def __init__(self, workspace=None, *, store=None):
        self.store = store or Store(workspace)
        self.routes = load_routes(self.store)

    def _history(self, db, intent):
        return [
            dict(r)
            for r in db.execute(
                """SELECT agent,count(*) AS total,
            sum(result='success') AS success, avg(quality) AS quality,
            (sum(quality)+1.0)/(count(*)+2) AS score FROM jobs
            WHERE owner=? AND intent=? AND finished IS NOT NULL GROUP BY agent""",
                (self.store.agent, intent),
            )
        ]

    def check(self, task, channel="webchat", *, context_budget=1200):
        task = self.store.validate_text(task)
        counts = {
            name: sum(kw in task.casefold() for kw in {w.casefold() for w in rule["kw"]})
            for name, rule in self.routes.items()
        }
        best = max(counts, key=counts.get)
        intent = best if counts[best] else "通用"
        agents = self.routes[best]["agents"] if counts[best] else [self.store.agent]
        context = MemoryRecall(self.store).get_context_for_topic(task[:512], context_budget)
        with self.store.connect(True) as db:
            history = self._history(db, intent)
            scores = {r["agent"]: r["score"] for r in history}
            ranked = sorted(agents, key=lambda a: -scores.get(a, 0.5))
            job = uuid4().hex
            started = self.store.clock()
            db.execute(
                "INSERT INTO jobs(id,owner,agent,task,intent,channel,started) VALUES(?,?,?,?,?,?,?)",
                (job, self.store.agent, ranked[0], task, intent, channel, started),
            )
        return {
            "task_id": job,
            "dispatch": bool(counts[best]),
            "intent": intent,
            "agent": ranked[0],
            "agents": ranked,
            "confidence": min(1, round(counts[best] / 3, 2)),
            "task": task,
            "ts": iso(started),
            "memory_hint": {"dispatch_history": history, "context": context},
        }

    def report(
        self,
        agent="",
        success=True,
        duration=None,
        notes="",
        reason="",
        *,
        task_id=None,
        quality=None,
        trace=None,
    ):
        if duration is not None and duration < 0:
            raise ValueError("耗时不能为负")
        if quality is None:
            quality = float(success)
        if not 0 <= quality <= 1:
            raise ValueError("质量分数须为 0–1")
        with self.store.connect(True) as db:
            if task_id is not None:
                row = db.execute(
                    "SELECT * FROM jobs WHERE id=? AND owner=?", (task_id, self.store.agent)
                ).fetchone()
            else:
                matches = db.execute(
                    """SELECT * FROM jobs WHERE owner=? AND finished IS NULL
                    AND (?='' OR agent=?) LIMIT 2""",
                    (self.store.agent, agent or "", agent or ""),
                ).fetchall()
                if len(matches) > 1:
                    raise ValueError("多个待完成任务，请指定 task_id")
                row = matches[0] if matches else None
            if not row or agent and row["agent"] != agent:
                raise KeyError("找不到匹配的任务")
            result = "success" if success else "fail"
            if row["finished"] is not None:
                if row["result"] != result:
                    raise ValueError("此任务已有不同结果")
                return {
                    "ok": True,
                    "task_id": row["id"],
                    "agent": row["agent"],
                    "success": success,
                    "duplicate": True,
                }
            detail = notes or reason
            finished = self.store.clock()
            db.execute(
                """UPDATE jobs SET finished=?,result=?,duration=?,detail=?,quality=?,trace=? WHERE id=?""",
                (
                    finished,
                    result,
                    duration if duration is not None else max(0, finished - row["started"]),
                    detail,
                    quality if success else 0,
                    json.dumps(trace or [], ensure_ascii=False),
                    row["id"],
                ),
            )
            if detail:
                self.store.add(
                    f"[{row['intent']} / {result}] {row['task'][:300]} — {detail[:2000]}",
                    kind="experience",
                    source="job:" + row["id"],
                    channel="dispatch",
                    importance=6,
                    db=db,
                )
        return {"ok": True, "task_id": row["id"], "agent": row["agent"], "success": success}

    def status(self):
        with self.store.connect() as db:
            agents = {
                r["agent"]: dict(r)
                for r in db.execute(
                    """SELECT agent,count(*) AS total,
                sum(result='success') AS success,sum(result='fail') AS fail,sum(duration) AS duration
                FROM jobs WHERE owner=? AND finished IS NOT NULL GROUP BY agent""",
                    (self.store.agent,),
                )
            }
        total = sum(v["total"] for v in agents.values())
        done = sum(v["success"] for v in agents.values())
        return {"total": total, "rate": f"{done / max(1, total):.0%}", "agents": agents}

    def clear(self):
        with self.store.connect(True) as db:
            db.execute("DELETE FROM jobs WHERE owner=?", (self.store.agent,))
        return self.status()

    def auto_dispatch(self, result, gateway_url=""):
        if not result.get("dispatch"):
            return {"ok": False, "reason": "无需派发"}
        if not gateway_url:
            return {
                "ok": True,
                "agent": result["agent"],
                "dispatched": False,
                "message": "未配置 gateway_url",
            }
        import httpx

        try:
            response = httpx.post(
                gateway_url,
                timeout=10,
                json={k: result[k] for k in ("task_id", "agent", "intent", "task")},
            )
            response.raise_for_status()
            return {"ok": True, "task_id": result["task_id"], "dispatched": True}
        except httpx.HTTPError:
            return {"ok": False, "error": "网关请求失败"}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["check", "report", "status", "clear"])
    parser.add_argument("args", nargs="*")
    parser.add_argument("--task-id")
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--gateway-url", default="")
    args = parser.parse_intermixed_args()
    dispatcher = Dispatcher()
    if args.command == "check":
        out = dispatcher.check(" ".join(args.args))
        if args.auto:
            out["auto_dispatch"] = dispatcher.auto_dispatch(out, args.gateway_url)
    elif args.command == "report":
        argv = args.args
        out = dispatcher.report(
            argv[0] if argv else "",
            len(argv) < 2 or argv[1] in ("success", "ok", "true"),
            next((float(a[2:]) for a in argv if a.startswith("d=")), None),
            task_id=args.task_id,
        )
    else:
        out = getattr(dispatcher, args.command)()
    print(json.dumps(out, ensure_ascii=False))
