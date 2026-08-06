"""
BYOK Key 录入（测试用 mock 实现）。
生产场景：Electron 主进程把用户 OS 钥匙串里的 Key 通过 IPC 注入 Sidecar。
"""
from __future__ import annotations

import uuid
from fastapi import APIRouter
from pydantic import BaseModel

from ..core.byok import store_key

router = APIRouter(prefix="/api/auth/byok", tags=["auth"])


class StoreIn(BaseModel):
    provider: str  # deepseek/jimeng/kling
    api_key: str


class StoreOut(BaseModel):
    byok_key_ref: str


@router.post("", response_model=StoreOut)
async def store(payload: StoreIn) -> StoreOut:
    ref = f"{payload.provider}:{uuid.uuid4()}"
    await store_key(ref, payload.api_key)
    return StoreOut(byok_key_ref=ref)