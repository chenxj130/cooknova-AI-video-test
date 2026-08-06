"""
Sidecar 入口：装配合规骨架 + 任务中心 + 节点 + 路由 + 后台同步。
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import auth as auth_api
from .api import capability as cap_api
from .api import compliance as compliance_api
from .api import local as local_api
from .api import pipeline as pipeline_api
from .api import project as project_api
from .api import publish_keys as publish_keys_api
from .api import retry as retry_api
from .api import task as task_api
from .core.config import settings
from .core.compliance import audit_log, feature_flags
from .core.task_queue import task_queue
from .nodes import text_gen, image_gen, video_gen, media_kit, auto_cut, face_swap, try_on, publish, m6_core, m6_aux

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
log = logging.getLogger("sidecar")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("sidecar starting on %s:%s", settings.host, settings.port)
    # 注册能力节点
    text_gen.register()
    image_gen.register()
    # 合规骨架预热
    await audit_log.init()
    await feature_flags.load_from_server()
    await feature_flags.start_background_sync()
    # 任务中心
    await task_queue.start()
    # 审计上报 + 清理周期任务
    asyncio.create_task(_audit_periodic())

    yield
    log.info("sidecar shutting down")


async def _audit_periodic() -> None:
    while True:
        await asyncio.sleep(60)
        try:
            n = await audit_log.upload_pending()
            if n:
                log.info("audit uploaded: %d", n)
            cleaned = await audit_log.cleanup_old()
            if cleaned:
                log.info("audit cleaned: %d", cleaned)
        except Exception as e:
            log.warning("audit periodic error: %s", e)


app = FastAPI(title="AI Platform Sidecar", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "app://."],  # Electron + Vite dev
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)
app.include_router(cap_api.router)
app.include_router(task_api.router)
app.include_router(auth_api.router)
app.include_router(compliance_api.router)
app.include_router(project_api.router)
app.include_router(pipeline_api.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": "0.3.0"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=settings.host, port=settings.port, reload=False)