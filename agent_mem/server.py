"""本地管理台与 HTTP API，同一个进程只允许访问固定身份。"""

import hashlib
import os
import secrets
import threading
import webbrowser
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from agent_mem import __version__
from agent_mem.core.dispatch import Dispatcher
from agent_mem.core.dispatch_logger import query_recent
from agent_mem.core.engine_v2 import MemoryEngine
from agent_mem.memory.memory_recall import MemoryRecall


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Entry(Input):
    text: str
    importance: int = Field(default=5, ge=1, le=10)
    kind: str | None = None
    channel: str = "http"
    ttl_days: float | None = None


class Correction(Input):
    text: str
    revision: int


class Grant(Input):
    recipient: str
    enabled: bool = True


class Task(Input):
    task: str
    channel: str = "http"


class Result(Input):
    success: bool
    notes: str = ""
    duration: float | None = Field(None, ge=0)
    quality: float | None = Field(None, ge=0, le=1)
    trace: list[str] = Field(default_factory=list)


def create_app(store, token):
    if not token:
        raise ValueError("需要访问令牌")
    app = FastAPI(
        title="AgentMem", version=__version__, docs_url=None, redoc_url=None, openapi_url=None
    )
    recall = MemoryRecall(store)
    dispatch = Dispatcher(store=store)
    web = Path(__file__).parent / "web"

    def authorized(authorization: str = Header("")):
        if not secrets.compare_digest(authorization.encode(), ("Bearer " + token).encode()):
            raise HTTPException(401, "请使用当前服务的访问令牌")

    api = APIRouter(prefix="/api", dependencies=[Depends(authorized)])

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "记录不存在或不可操作"}, status_code=404)

    @app.get("/")
    def page():
        return FileResponse(web / "index.html")

    @app.get("/app.js")
    def script():
        return FileResponse(web / "app.js", media_type="application/javascript")

    @app.get("/favicon.svg")
    def favicon():
        return FileResponse(web / "favicon.svg")

    @app.get("/style.css")
    def style():
        return FileResponse(web / "style.css")

    @api.get("/status")
    def status():
        return {
            "scope": asdict(store.scope),
            **MemoryEngine(store).get_status(),
            "jobs": dispatch.status(),
        }

    @api.get("/memories")
    def memories(
        q: str = "",
        archive: bool = False,
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        if q.strip():
            return recall.search(q, offset + limit, archive=archive)[offset:]
        return store.rows(archive=archive)[offset : offset + limit]

    @api.post("/memories")
    def write(body: Entry):
        return {"id": store.add(**body.model_dump())}

    @api.patch("/memories/{mid}")
    def correct(mid: str, body: Correction):
        return {"revision": store.correct(mid, body.text, body.revision)}

    @api.delete("/memories/{mid}")
    def delete(mid: str, revision: int):
        store.delete(mid, revision)
        return {"deleted": True}

    @api.get("/memories/{mid}/history")
    def history(mid: str):
        return store.history(mid)

    @api.post("/memories/{mid}/share")
    def share(mid: str, body: Grant):
        store.share(mid, body.recipient, body.enabled)
        return {"shared": body.enabled}

    @api.get("/context")
    def context(topic: str, budget: int = Query(1200, ge=1, le=10000)):
        return {"context": recall.get_context_for_topic(topic, budget)}

    @api.get("/graph")
    def graph():
        return MemoryEngine(store).graph()

    @api.get("/jobs")
    def jobs():
        return query_recent(100, store=store)

    @api.post("/jobs")
    def assign(body: Task):
        return dispatch.check(body.task, body.channel)

    @api.post("/jobs/{task_id}")
    def finish(task_id: str, body: Result):
        return dispatch.report(task_id=task_id, **body.model_dump())

    app.include_router(api)
    return app


def serve(store, port, open_page=False):
    import uvicorn

    key = hashlib.sha256(store.agent.encode()).hexdigest()[:24]
    path = store.base / ("access-" + key + ".token")
    if not path.exists():
        with os.fdopen(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32))
    token = path.read_text().strip()
    print(f"本地访问令牌文件 {path}", flush=True)
    app = create_app(store, token)
    if open_page:
        # 只在端口成功绑定后打开浏览器。片段不会发送到 HTTP 日志。
        import socket

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/#" + token
            server = uvicorn.Server(uvicorn.Config(app, access_log=False))

            def launch():
                import time

                while not server.started and not server.should_exit:
                    time.sleep(0.05)
                if server.started:
                    webbrowser.open(url)

            threading.Thread(target=launch, daemon=True).start()
            server.run(sockets=[sock])
    else:
        uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)
