"""云后端入口：装配路由 + 启动事件建表。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import auth, beta, commerce, compliance, pricing, proxy, tenants, wallet
from .core.config import settings
from .core.db import Base, engine

logging.basicConfig(level="INFO", format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("server")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("ai-server starting")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    log.info("ai-server shutting down")


app = FastAPI(title="AI Platform Server", version="0.3.0", lifespan=lifespan)
# 安全审计 C-6 (2026-08-06): 不允许 allow_origins=["*"] + allow_credentials=True
# development: localhost + Capacitor 同源（settings.cors_allowed_origins 默认值）
# production: 必须通过 AI_SERVER_CORS_ALLOWED_ORIGINS 设置白名单（不允许通配）
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Sidecar-Token"],
)

app.include_router(auth.router)
app.include_router(wallet.router)
app.include_router(proxy.router)
app.include_router(compliance.router)
app.include_router(pricing.router)
app.include_router(commerce.router)
app.include_router(tenants.router)
app.include_router(beta.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": "0.3.0"}


if __name__ == "__main__":
    import uvicorn
    # 安全审计 C-6: dev (默认) 绑 127.0.0.1；生产通过 AI_SERVER_ENVIRONMENT=production + AI_SERVER_SERVER_HOST=0.0.0.0 切换
    uvicorn.run(
        "main:app",
        host=settings.server_host,
        port=settings.server_port,
        reload=False,
    )